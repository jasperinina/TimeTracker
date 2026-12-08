"""Замер показателя «бездействие обнаружено в 4 из 5 проверок с задержкой не более 15 с
после порога» (ФТ-8) на настоящих компонентах учета времени.

Условия: Windows, источник простоя — GetLastInputInfo (WindowsIdleSource), системные
часы, обычный TimerController с опросом раз в секунду, временная БД. Порог уменьшен
до 30 с (минимальный допустимый), чтобы пять проверок заняли несколько минут.

Проверка: таймер идет, ввода нет; ждем сигнала idle_started. Задержка = простой
в момент сигнала (по GetLastInputInfo, мс) минус порог. Затем возвращение
имитируется программным сдвигом мыши (SendInput на 1 px и обратно) и проверяется,
что пришел вопрос idle_returned. Если за время проверки был настоящий ввод
пользователя раньше порога, попытка не засчитывается и повторяется.

Запуск: .venv\\Scripts\\python docs\\denis\\report\\idle_measure.py
Результат — idle_measure.json рядом со скриптом.
"""

import ctypes
import json
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.db import init_db  # noqa: E402
from app.core.events import TimerEvents  # noqa: E402
from app.timetracking.idle import IdleSettings, WindowsIdleSource  # noqa: E402
from app.timetracking.models import IdleResolution  # noqa: E402
from app.timetracking.module import TimeTracking  # noqa: E402
from app.timetracking.projects import ProjectDraft, TaskDraft  # noqa: E402
from app.timetracking.ui.controller import TimerController  # noqa: E402

THRESHOLD_S = 30
CHECKS = 5
MAX_DELAY_S = 15
ATTEMPT_TIMEOUT_S = THRESHOLD_S + 60
MAX_ATTEMPTS = 60
MOUSEEVENTF_MOVE = 0x0001


def nudge_mouse() -> None:
    user32 = ctypes.windll.user32
    user32.mouse_event(MOUSEEVENTF_MOVE, 1, 0, 0, 0)
    user32.mouse_event(MOUSEEVENTF_MOVE, -1, 0, 0, 0)


def wait(signal, timeout_s: float, condition=None):
    """Ждет сигнал; condition() → False прерывает ожидание (настоящий ввод)."""
    loop = QEventLoop()
    result = {}

    def got(*args):
        result["args"] = args
        result["at"] = time.perf_counter()
        loop.quit()

    signal.connect(got)
    checker = QTimer()
    checker.setInterval(200)
    deadline = time.perf_counter() + timeout_s

    def check():
        if time.perf_counter() > deadline or (condition is not None and not condition()):
            loop.quit()

    checker.timeout.connect(check)
    checker.start()
    loop.exec()
    checker.stop()
    signal.disconnect(got)
    return result


def main() -> int:
    if sys.platform != "win32":
        print("Замер выполняется только на Windows")
        return 1
    app = QApplication.instance() or QApplication(sys.argv)
    workdir = Path(tempfile.mkdtemp(prefix="idle-measure-"))
    session_factory = init_db(workdir / "measure.db")
    source = WindowsIdleSource()
    tt = TimeTracking(session_factory, events=TimerEvents(), idle_source=source)
    tt.idle.save_settings(IdleSettings(THRESHOLD_S))
    project = tt.projects.create(ProjectDraft(name="Замер"))
    task = tt.tasks.create(project.id, TaskDraft(name="Проверка бездействия"))
    controller = TimerController(tt.timer, tt.clock, idle=tt.idle, idle_source=source)
    controller.start(task.id)

    checks = []
    skipped = []
    attempts = 0
    nudge_mouse()  # начать отсчет простоя с известного момента
    while len(checks) < CHECKS and attempts < MAX_ATTEMPTS:
        attempts += 1
        started = datetime.now().isoformat(timespec="seconds")
        previous = {"idle": source.idle_seconds() or 0.0}

        def still_no_input():
            current = source.idle_seconds() or 0.0
            ok = current + 0.5 >= previous["idle"]
            if not ok:
                previous["reason"] = f"ввод: простой {previous['idle']:.1f} → {current:.1f} с"
            previous["idle"] = current
            return ok

        went = wait(controller.idle_started, ATTEMPT_TIMEOUT_S, still_no_input)
        if "args" not in went:
            reason = previous.get("reason") or (
                f"нет сигнала за {ATTEMPT_TIMEOUT_S} с; простой {source.idle_seconds():.1f} с, "
                f"детектор: {controller.idle_detector.is_idle}, "
                f"состояние: {controller.status.state}, опрос: {controller._idle_poll.isActive()}"
            )
            skipped.append({"attempt": attempts, "reason": reason})
            print(f"Попытка {attempts} не засчитана: {reason}")
            continue
        idle_at_signal = source.idle_seconds()
        delay = idle_at_signal - THRESHOLD_S
        nudge_mouse()
        back = wait(controller.idle_returned, 5)
        returned = "args" in back
        info = back["args"][0] if returned else None
        record = {
            "attempt": attempts,
            "started": started,
            "idle_at_signal_s": round(idle_at_signal, 3),
            "delay_after_threshold_s": round(delay, 3),
            "detected": True,
            "within_15s": delay <= MAX_DELAY_S,
            "return_detected": returned,
            "idle_interval_s": round(info.seconds(info.ended_at), 1) if info else None,
        }
        checks.append(record)
        print(f"Проверка {len(checks)}: задержка {delay:.2f} с, возврат замечен: {returned}")
        if info is not None:
            tt.idle.resolve(info.id, IdleResolution.WORK)
        nudge_mouse()

    controller.stop()
    passed = sum(1 for c in checks if c["detected"] and c["within_15s"])
    result = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "conditions": {
            "os": "Windows",
            "source": "GetLastInputInfo (WindowsIdleSource)",
            "threshold_s": THRESHOLD_S,
            "poll_interval_s": 1,
            "return": "программный сдвиг мыши SendInput (mouse_event) на 1 px",
            "db": "временная",
        },
        "attempts": attempts,
        "checks": checks,
        "skipped": skipped,
        "passed": passed,
        "of": len(checks),
        "criterion": "не менее 4 из 5, задержка не более 15 с",
        "ok": len(checks) == CHECKS and passed >= 4,
        "max_delay_s": max((c["delay_after_threshold_s"] for c in checks), default=None),
    }
    out = Path(__file__).with_name("idle_measure.json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("passed", "of", "ok", "max_delay_s")}))
    app.quit()
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
