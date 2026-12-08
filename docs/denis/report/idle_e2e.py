"""Сквозная проверка бездействия в главном окне так же, как в обычном запуске
(MainWindow без подменных часов → источник простоя GetLastInputInfo).

Временная БД, порог 30 с. Таймер запускается, ввода нет дольше порога, затем
возвращение имитируется сдвигом мыши — должно открыться окно «Вас не было …»,
поверх главного окна. Скриншот окна с вопросом — idle_e2e.png (в этой же папке),
итог — idle_e2e.json.

Запуск: .venv\\Scripts\\python docs\\denis\\report\\idle_e2e.py
"""

import ctypes
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.db import init_db  # noqa: E402
from app.core.main_window import MainWindow  # noqa: E402
from app.core.ui.theme import theme  # noqa: E402
from app.timetracking.idle import IdleSettings, WindowsIdleSource  # noqa: E402
from app.timetracking.projects import ProjectDraft, TaskDraft  # noqa: E402
from app.timetracking.ui.idle_dialog import Choice, IdleDialog  # noqa: E402

THRESHOLD_S = 30
OUT = Path(__file__).resolve().parent


def nudge_mouse() -> None:
    ctypes.windll.user32.mouse_event(0x0001, 1, 0, 0, 0)
    ctypes.windll.user32.mouse_event(0x0001, -1, 0, 0, 0)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    theme().install(app)
    session_factory = init_db(Path(tempfile.mkdtemp(prefix="idle-e2e-")) / "e2e.db")
    window = MainWindow(session_factory)
    window.resize(1024, 680)
    window.show()
    tt = window.timetracking
    result = {"source": type(tt.idle_source).__name__, "threshold_s": THRESHOLD_S}
    tt.idle.save_settings(IdleSettings(THRESHOLD_S))
    project = tt.projects.create(ProjectDraft(name="Редизайн сайта"))
    task = tt.tasks.create(project.id, TaskDraft(name="Макет главной"))
    window.timer_controller.start(task.id)
    started = time.monotonic()
    source = WindowsIdleSource()
    state = {"nudged": False}

    def watch() -> None:
        elapsed = time.monotonic() - started
        dialogs = [w for w in app.topLevelWidgets() if isinstance(w, IdleDialog) and w.isVisible()]
        if dialogs:
            dialog = dialogs[0]
            app.processEvents()
            shot = window.grab()
            painter = QPainter(shot)
            painter.drawPixmap(0, 0, dialog.grab())
            painter.end()
            shot.save(str(OUT / "idle_e2e.png"))
            result.update(
                ok=True,
                dialog_title=dialog.title_label.text(),
                pending_before_answer=len(tt.idle.pending()),
                seconds_to_dialog=round(elapsed, 1),
            )
            dialog.choose(Choice.WORK)
            QTimer.singleShot(500, finish)
            return
        if not state["nudged"] and window.timer_controller.idle_detector.is_idle:
            result["idle_detected_after_s"] = round(source.idle_seconds() or 0, 2)
            state["nudged"] = True
            nudge_mouse()
        if elapsed > THRESHOLD_S + 90:
            result.update(ok=False, reason="вопрос не появился (был ввод пользователя?)")
            finish()
            return
        QTimer.singleShot(200, watch)

    def finish() -> None:
        result["pending_after_answer"] = len(tt.idle.pending())
        window.timer_controller.stop()
        (OUT / "idle_e2e.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(result, ensure_ascii=False))
        window.hide()
        app.quit()

    nudge_mouse()
    QTimer.singleShot(200, watch)
    app.exec()
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main())
