"""Замеры показателей «точность учета» и «сохранность истории» с первичным журналом.

Все проверки идут на настоящих сервисах учета времени (TimerService, TimerController),
системных часах и временных файлах БД SQLite, каждая — в отдельном процессе Python,
как при обычной работе приложения.

1. Точность: 3 сеанса по 10 мин (параллельно, у каждого своя БД). Длительность записи
   в БД сравнивается с монотонным таймером операционной системы (time.monotonic).
2. Штатное завершение: 5 циклов «процесс: старт – 3 с – стоп – выход»; затем новый
   процесс открывает ту же БД и проверяет, что все записи сохранены и закрыты.
3. Аварийное завершение: 5 циклов «процесс: старт – учет 40–55 с – SIGKILL»; новый
   процесс должен найти незавершенную сессию и время последней активности не дальше
   30 с от момента сбоя, затем закрыть запись по этому времени (как диалог П2 · 08).
4. Сон: процесс с TimerController и идущим таймером замораживается сигналом SIGSTOP
   на 130 с (как процессы при сне компьютера), затем SIGCONT. Контроллер должен
   заметить опоздавший секундный тик и перевести таймер в «незавершенную сессию».

Запуск из корня проекта: .venv/bin/python docs/denis/report/history_measure.py
Журнал — history_measure_log.txt, итоги — history_measure.json рядом со скриптом.
"""

import json
import os
import platform
import random
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
OUT = Path(__file__).resolve().parent
LOG = OUT / "history_measure_log.txt"
PY = sys.executable

PRECISION_S = 600
PRECISION_RUNS = 3
CYCLES = 5
SLEEP_FREEZE_S = 130


def log(text: str) -> None:
    line = f"{datetime.now():%H:%M:%S} {text}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def tracking(db: Path, clock=None):
    from app.core.db import init_db
    from app.timetracking.module import TimeTracking

    return TimeTracking(init_db(db), clock=clock)


def first_task(tt) -> int:
    from app.timetracking.projects import ProjectDraft, TaskDraft

    tasks = tt.tasks.search("")
    if tasks:
        return tasks[0].id
    project = tt.projects.create(ProjectDraft(name="Замер"))
    return tt.tasks.create(project.id, TaskDraft(name="Проверка сохранности")).id


def entries(db: Path) -> list[dict]:
    import sqlite3

    with sqlite3.connect(db) as con:
        rows = con.execute(
            "SELECT id, started_at, ended_at, last_seen_at FROM time_entry ORDER BY id"
        ).fetchall()
    keys = ("id", "started_at", "ended_at", "last_seen_at")
    return [dict(zip(keys, r, strict=True)) for r in rows]


# --- процессы-исполнители ---------------------------------------------------------


def worker_precision(db: Path, seconds: float) -> None:
    from app.timetracking.timer import HEARTBEAT_INTERVAL_S

    tt = tracking(db)
    task_id = first_task(tt)
    tt.timer.start(task_id)
    t0 = time.monotonic()
    next_beat = t0 + HEARTBEAT_INTERVAL_S
    while (now := time.monotonic()) < t0 + seconds:
        if now >= next_beat:
            tt.timer.heartbeat()
            next_beat += HEARTBEAT_INTERVAL_S
        time.sleep(min(0.05, t0 + seconds - now))
    tt.timer.stop()
    elapsed = time.monotonic() - t0
    status = entries(db)[-1]
    print(json.dumps({"monotonic_s": elapsed, "entry": status}))


def worker_normal(db: Path) -> None:
    tt = tracking(db)
    tt.timer.start(first_task(tt))
    time.sleep(3)
    tt.timer.stop()


def worker_crash(db: Path) -> None:
    """Учет идет с отметкой активности раз в 30 с, пока процесс не убьют."""
    from app.timetracking.timer import HEARTBEAT_INTERVAL_S

    tt = tracking(db)
    tt.timer.start(first_task(tt))
    print("started", flush=True)
    while True:
        time.sleep(HEARTBEAT_INTERVAL_S)
        tt.timer.heartbeat()


def worker_sleep(db: Path, result: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from app.timetracking.timer import TimerState
    from app.timetracking.ui.controller import TimerController

    app = QApplication([])
    tt = tracking(db)
    controller = TimerController(tt.timer, tt.clock)
    controller.start(first_task(tt))
    data = {"detected": False}

    def detected():
        data["detected"] = True
        data["state"] = controller.status.state.value
        data["at"] = datetime.now().isoformat(timespec="seconds")
        app.quit()

    controller.unfinished_detected.connect(detected)
    print("started", flush=True)
    QTimer.singleShot((SLEEP_FREEZE_S + 60) * 1000, app.quit)
    app.exec()
    data["timer_state"] = tt.timer.state.value
    data["unfinished"] = tt.timer.state is TimerState.UNFINISHED
    result.write_text(json.dumps(data), encoding="utf-8")


def check_db(db: Path) -> None:
    """Новый процесс: состояние таймера после перезапуска приложения."""
    tt = tracking(db)
    status = tt.timer.status()
    out = {"state": status.state.value, "entries": entries(db)}
    if status.last_seen_at is not None:
        out["last_seen_at"] = status.last_seen_at.isoformat()
    print(json.dumps(out))


def resolve_db(db: Path) -> None:
    tt = tracking(db)
    status = tt.timer.status()
    tt.timer.resolve_unfinished(status.last_seen_at)
    print(json.dumps({"state": tt.timer.state.value, "entries": entries(db)}))


# --- сценарии проверки --------------------------------------------------------------


def run(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([PY, __file__, *args], capture_output=True, text=True, check=True,
                          cwd=ROOT, **kw)


def json_out(proc) -> dict:
    return json.loads(proc.stdout.strip().splitlines()[-1])


def precision(tmp: Path) -> list[dict]:
    log(f"Точность: {PRECISION_RUNS} сеанса по {PRECISION_S // 60} мин, у каждого своя БД")
    procs = [
        subprocess.Popen([PY, __file__, "worker-precision", str(tmp / f"precision{i}.db"),
                          str(PRECISION_S)], stdout=subprocess.PIPE, text=True, cwd=ROOT)
        for i in range(1, PRECISION_RUNS + 1)
    ]
    out = []
    for i, p in enumerate(procs, 1):
        data = json.loads(p.communicate()[0].strip().splitlines()[-1])
        e = data["entry"]
        start = datetime.fromisoformat(e["started_at"])
        end = datetime.fromisoformat(e["ended_at"])
        db_s = (end - start).total_seconds()
        dev = db_s - data["monotonic_s"]
        log(f"  сеанс {i}: запись {e['started_at'][11:19]}–{e['ended_at'][11:19]} UTC, "
            f"в БД {db_s:.0f} с, эталон {data['monotonic_s']:.1f} с, отклонение {dev:+.1f} с")
        out.append({"db_s": db_s, "monotonic_s": round(data["monotonic_s"], 3),
                    "deviation_s": round(dev, 3)})
    return out


def normal(tmp: Path) -> dict:
    db = tmp / "normal.db"
    log(f"Штатное завершение: {CYCLES} циклов «старт – 3 с – стоп – выход процесса»")
    for i in range(1, CYCLES + 1):
        run("worker-normal", str(db))
        log(f"  цикл {i}: процесс завершился с кодом 0")
    data = json_out(run("check", str(db)))
    closed = [e for e in data["entries"] if e["ended_at"]]
    for e in data["entries"]:
        s = datetime.fromisoformat(e["started_at"])
        f = datetime.fromisoformat(e["ended_at"])
        log(f"  запись {e['id']}: {e['started_at'][11:19]}–{e['ended_at'][11:19]} UTC, "
            f"{(f - s).total_seconds():.0f} с")
    log(f"  новый процесс: состояние таймера «{data['state']}», записей {len(data['entries'])},"
        f" закрыто {len(closed)}")
    return {"cycles": CYCLES, "saved": len(data["entries"]), "closed": len(closed),
            "state_after": data["state"]}


def crash(tmp: Path) -> dict:
    db = tmp / "crash.db"
    log(f"Аварийное завершение: {CYCLES} циклов «старт – учет 40–55 с – SIGKILL»")
    results = []
    for i in range(1, CYCLES + 1):
        p = subprocess.Popen([PY, __file__, "worker-crash", str(db)], stdout=subprocess.PIPE,
                             text=True, cwd=ROOT)
        p.stdout.readline()
        time.sleep(random.uniform(40, 55))
        killed = datetime.now().astimezone()
        p.send_signal(signal.SIGKILL)
        p.wait()
        data = json_out(run("check", str(db)))
        last = datetime.fromisoformat(data["last_seen_at"])
        loss = (killed - last).total_seconds()
        res = json_out(run("resolve", str(db)))
        entry = res["entries"][-1]
        ok = data["state"] == "unfinished" and 0 <= loss <= 30 and entry["ended_at"] is not None
        log(f"  цикл {i}: SIGKILL в {killed:%H:%M:%S}, код {p.returncode}; новый процесс: "
            f"«{data['state']}», последняя активность {last.astimezone():%H:%M:%S}, "
            f"потеря {loss:.1f} с; запись закрыта в {entry['ended_at'][11:19]} UTC")
        results.append({"state": data["state"], "loss_s": round(loss, 1), "ok": ok})
    log(f"  итог: записей в БД {len(res['entries'])}, открытых "
        f"{sum(1 for e in res['entries'] if not e['ended_at'])}")
    return {"cycles": CYCLES, "ok": sum(r["ok"] for r in results), "runs": results}


def sleep(tmp: Path) -> dict:
    log(f"Сон: {CYCLES} процессов с идущим таймером заморожены SIGSTOP на {SLEEP_FREEZE_S} с")
    procs = []
    for i in range(1, CYCLES + 1):
        db, res = tmp / f"sleep{i}.db", tmp / f"sleep{i}.json"
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        p = subprocess.Popen([PY, __file__, "worker-sleep", str(db), str(res)],
                             stdout=subprocess.PIPE, text=True, cwd=ROOT, env=env)
        p.stdout.readline()
        procs.append((p, db, res))
    time.sleep(2)
    stopped = datetime.now()
    for p, _, _ in procs:
        p.send_signal(signal.SIGSTOP)
    time.sleep(SLEEP_FREEZE_S)
    for p, _, _ in procs:
        p.send_signal(signal.SIGCONT)
    log(f"  SIGSTOP {stopped:%H:%M:%S}, SIGCONT {datetime.now():%H:%M:%S}")
    ok = 0
    for i, (p, db, res) in enumerate(procs, 1):
        p.wait(timeout=120)
        data = json.loads(res.read_text(encoding="utf-8"))
        after = json_out(run("check", str(db)))
        good = data["detected"] and data["unfinished"]
        ok += good
        log(f"  процесс {i}: опоздание тика замечено {data.get('at', '—')[11:]}, "
            f"состояние «{data['timer_state']}»; новый процесс: «{after['state']}»")
    return {"cycles": CYCLES, "ok": ok, "freeze_s": SLEEP_FREEZE_S}


def main() -> None:
    LOG.write_text("", encoding="utf-8")
    log(f"Среда: {platform.system()} {platform.mac_ver()[0] or platform.release()} "
        f"({platform.machine()}), Python {platform.python_version()}; системные часы, "
        "временные БД SQLite с миграциями до 0004")
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        prec = subprocess.Popen([PY, __file__, "measure-precision", str(tmp)], cwd=ROOT,
                                stdout=subprocess.PIPE, text=True)
        result = {"normal": normal(tmp), "crash": crash(tmp), "sleep": sleep(tmp)}
        result["precision"] = json.loads(prec.communicate()[0].strip().splitlines()[-1])
    (OUT / "history_measure.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    log("Готово")


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["main"]
    if cmd == "main":
        main()
    elif cmd == "measure-precision":
        print(json.dumps(precision(Path(args[0]))))
    elif cmd == "worker-precision":
        worker_precision(Path(args[0]), float(args[1]))
    elif cmd == "worker-normal":
        worker_normal(Path(args[0]))
    elif cmd == "worker-crash":
        worker_crash(Path(args[0]))
    elif cmd == "worker-sleep":
        worker_sleep(Path(args[0]), Path(args[1]))
    elif cmd == "check":
        check_db(Path(args[0]))
    elif cmd == "resolve":
        resolve_db(Path(args[0]))
