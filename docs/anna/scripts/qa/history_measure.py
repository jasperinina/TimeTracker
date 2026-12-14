"""Проверка показателя «сохранность истории» сессий концентрации с первичным журналом.

Три случая проверяются отдельно, каждая проверка — в отдельном процессе Python, как
при обычной работе приложения, на настоящем SessionService и временной базе SQLite.
Блокировщик — MemoryBlocker (правила в памяти): проверяется запись сессий и их
закрытие, а не системные ограничения (они проверены отдельными сериями в Windows).

1. Штатное завершение: 5 циклов «процесс: запуск сессии 5 мин – завершение по времени
   или досрочно – выход»; время в этих циклах управляемое (каждый цикл — следующие
   10 минут), чтобы не ждать 5 минут; новый процесс читает историю.
2. Аварийное завершение: 5 циклов «процесс: запуск сессии – SIGKILL»; новый процесс
   выполняет восстановление при запуске (SessionService.recover), как app.main.
3. Сон: 5 процессов с SessionController (проверка раз в 1 с) и сессией 5 мин
   замораживаются SIGSTOP на 330 с, затем SIGCONT. Первая же проверка после
   «пробуждения» должна завершить просроченную сессию с причиной completed.

Запуск из корня проекта: .venv/bin/python docs/anna/scripts/qa/history_measure.py
Журнал — docs/anna/drafts/qa/history-measure/history_measure_log.txt, итоги — .json.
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
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "anna" / "drafts" / "qa" / "history-measure"
LOG = OUT / "history_measure_log.txt"
PY = sys.executable
CYCLES = 5
SLEEP_FREEZE_S = 330
APP = r"C:\Program Files\Telegram Desktop\Telegram.exe"


def log(text: str) -> None:
    line = f"{datetime.now():%H:%M:%S} {text}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def services(db: Path, now=None):
    from app.core.db import init_db
    from app.focus.blocker.base import MemoryBlocker
    from app.focus.domain.profiles import ProfileDraft, ProfileService
    from app.focus.domain.sessions import SessionService

    factory = init_db(db)
    profiles = ProfileService(factory)
    existing = profiles.list()
    profile = existing[0] if existing else profiles.create(
        ProfileDraft("Глубокая работа", 5, sites=("youtube.com", "vk.com"), apps=(APP,)))
    kwargs = {"now": now} if now else {}
    return SessionService(factory, MemoryBlocker(), **kwargs), profile.id


def history(db: Path) -> list[dict]:
    service, _ = services(db)
    return [{"id": s.id, "reason": s.end_reason.value if s.end_reason else None,
             "started": s.started_at.isoformat(timespec="seconds"),
             "ended": s.ended_at.isoformat(timespec="seconds") if s.ended_at else None}
            for s in service.history()]


# --- процессы-исполнители -------------------------------------------------------


def worker_normal(db: Path, early: bool, offset_min: int) -> None:
    # управляемое время: каждый цикл — следующие 10 минут, сессии не пересекаются
    base = timedelta(minutes=offset_min)
    shift = [base]
    service, pid = services(db, now=lambda: datetime.now(UTC) + shift[0])
    info = service.start(service.preview(pid))
    if early:
        shift[0] = base + timedelta(minutes=2)
        service.stop(info.id)
    else:
        shift[0] = base + timedelta(minutes=5, seconds=1)
        service.tick()


def worker_crash(db: Path) -> None:
    service, pid = services(db)
    service.start(service.preview(pid))
    print("started", flush=True)
    while True:
        time.sleep(1)


def worker_recover(db: Path) -> None:
    service, _ = services(db)
    info = service.recover()
    print(json.dumps({"recovered": info.id if info else None,
                      "active": service.active() is not None}))


def worker_sleep(db: Path, result: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from app.focus.ui.session_controller import SessionController

    app = QApplication([])
    service, pid = services(db)
    controller = SessionController(service)
    controller.start(service.preview(pid))
    data = {}

    def finished(info):
        data["reason"] = info.end_reason.value
        data["planned_end"] = info.planned_end_at.isoformat(timespec="seconds")
        data["ended"] = info.ended_at.isoformat(timespec="seconds")
        data["finished_local"] = datetime.now().strftime("%H:%M:%S")
        app.quit()

    controller.finished.connect(finished)
    print("started", flush=True)
    QTimer.singleShot((SLEEP_FREEZE_S + 120) * 1000, app.quit)
    app.exec()
    result.write_text(json.dumps(data), encoding="utf-8")


# --- сценарии -------------------------------------------------------------------


def run(*args: str) -> str:
    return subprocess.run([PY, __file__, *args], capture_output=True, text=True, check=True,
                          cwd=ROOT).stdout


def normal(tmp: Path) -> dict:
    db = tmp / "normal.db"
    log(f"Штатное завершение: {CYCLES} циклов «запуск сессии – завершение – выход процесса»")
    for i in range(1, CYCLES + 1):
        early = i % 2 == 0
        run("worker-normal", str(db), "early" if early else "time", str((i - 1) * 10))
        log(f"  цикл {i}: сессия завершена {'досрочно' if early else 'по времени'}, "
            "процесс завершился с кодом 0")
    rows = history(db)
    for r in sorted(rows, key=lambda r: r["id"]):
        log(f"  сессия {r['id']}: {r['started'][11:19]}–{r['ended'][11:19]} UTC, "
            f"причина {r['reason']}")
    log(f"  новый процесс: в истории {len(rows)} сессий")
    return {"cycles": CYCLES, "saved": len(rows),
            "reasons": sorted(r["reason"] for r in rows)}


def crash(tmp: Path) -> dict:
    db = tmp / "crash.db"
    log(f"Аварийное завершение: {CYCLES} циклов «запуск сессии – учёт 5–15 с – SIGKILL»")
    ok = 0
    for i in range(1, CYCLES + 1):
        p = subprocess.Popen([PY, __file__, "worker-crash", str(db)], stdout=subprocess.PIPE,
                             text=True, cwd=ROOT)
        p.stdout.readline()
        time.sleep(random.uniform(5, 15))
        killed = datetime.now()
        p.send_signal(signal.SIGKILL)
        p.wait()
        res = json.loads(run("worker-recover", str(db)).strip().splitlines()[-1])
        last = history(db)[0]
        good = res["recovered"] is not None and not res["active"] and last["reason"] == "recovered"
        ok += good
        log(f"  цикл {i}: SIGKILL в {killed:%H:%M:%S}, код {p.returncode}; новый процесс: "
            f"сессия {res['recovered']} закрыта с причиной {last['reason']}, "
            f"активных сессий нет: {not res['active']}")
    log(f"  итог: в истории {len(history(db))} сессий")
    return {"cycles": CYCLES, "ok": ok}


def sleep(tmp: Path) -> dict:
    log(f"Сон: {CYCLES} процессов с сессией 5 мин заморожены SIGSTOP на {SLEEP_FREEZE_S} с")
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
    resumed = datetime.now()
    for p, _, _ in procs:
        p.send_signal(signal.SIGCONT)
    log(f"  SIGSTOP {stopped:%H:%M:%S}, SIGCONT {resumed:%H:%M:%S}")
    ok = 0
    for i, (p, db, res) in enumerate(procs, 1):
        p.wait(timeout=180)
        data = json.loads(res.read_text(encoding="utf-8"))
        rows = history(db)
        good = data.get("reason") == "completed" and len(rows) == 1
        ok += good
        log(f"  процесс {i}: сессия закрыта в {data.get('finished_local', '—')} (местное), "
            f"причина {data.get('reason')}; новый процесс: в истории {len(rows)}")
    return {"cycles": CYCLES, "ok": ok, "freeze_s": SLEEP_FREEZE_S}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.write_text("", encoding="utf-8")
    log(f"Среда: macOS {platform.mac_ver()[0]} ({platform.machine()}), Python "
        f"{platform.python_version()}; SessionService, MemoryBlocker, временные БД SQLite")
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        result = {"normal": normal(tmp), "crash": crash(tmp), "sleep": sleep(tmp)}
    (OUT / "history_measure.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    log("Готово")


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["main"]
    if cmd == "main":
        main()
    elif cmd == "worker-normal":
        worker_normal(Path(args[0]), args[1] == "early", int(args[2]))
    elif cmd == "worker-crash":
        worker_crash(Path(args[0]))
    elif cmd == "worker-recover":
        worker_recover(Path(args[0]))
    elif cmd == "worker-sleep":
        worker_sleep(Path(args[0]), Path(args[1]))
