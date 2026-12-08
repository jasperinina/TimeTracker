"""Скриншоты реализованного вопроса о бездействии (П2 · 04 / 04б / 04в / 04г) для отчета.

Окно 1024×680 поверх раздела «Сегодня», временная БД с демо-данными справочника
макетов (вт 10 ноября: «Макет главной» с 13:15, отсутствие 14:05–14:28, сейчас 14:32).
Запуск: .venv\\Scripts\\python docs\\denis\\report\\idle_screens.py
"""

import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.db import init_db  # noqa: E402
from app.core.main_window import MainWindow  # noqa: E402
from app.core.ui.theme import ThemeMode, theme  # noqa: E402
from app.timetracking.clock import FakeClock  # noqa: E402
from app.timetracking.idle import IdleMode  # noqa: E402
from app.timetracking.projects import ProjectDraft, TaskDraft  # noqa: E402
from app.timetracking.ui.idle_dialog import (  # noqa: E402
    IdleActions,
    IdleDialog,
    MultiIdleDialog,
    OtherTaskDialog,
    PartialDialog,
)

OUT = Path(__file__).resolve().parent
TZ = datetime.now().astimezone().tzinfo


def local(hour: int, minute: int) -> datetime:
    return datetime(2026, 11, 10, hour, minute, tzinfo=TZ)


def compose(window: MainWindow, dialog) -> QPixmap:
    window.show()
    dialog.setGeometry(window.geometry())
    dialog.show()
    QApplication.processEvents()
    base = window.grab()
    painter = QPainter(base)
    painter.drawPixmap(0, 0, dialog.grab())
    painter.end()
    dialog.hide()
    return base


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    theme().install(app)
    session_factory = init_db(Path(tempfile.mkdtemp(prefix="idle-screens-")) / "demo.db")
    clock = FakeClock(local(13, 15))
    window = MainWindow(session_factory, clock)
    window.resize(1024, 680)
    tt = window.timetracking
    redesign = tt.projects.create(
        ProjectDraft(name="Редизайн сайта", client="Студия «Север»", color="indigo")
    )
    task = tt.tasks.create(redesign.id, TaskDraft(name="Макет главной"))
    tt.tasks.create(redesign.id, TaskDraft(name="Созвоны с клиентом"))
    cafe = tt.projects.create(
        ProjectDraft(name="Лендинг для кофейни", client="Кофейня «Зерно»", color="orange")
    )
    tt.tasks.create(cafe.id, TaskDraft(name="Дизайн главной"))
    internal = tt.projects.create(ProjectDraft(name="Внутренние", color="teal"))
    tt.tasks.create(internal.id, TaskDraft(name="Планирование"))

    window.timer_controller.start(task.id)
    clock.set(local(14, 30))
    period_id = tt.idle.went_idle(local(14, 5), task.id, IdleMode.ASK)
    info = tt.idle.came_back(period_id, local(14, 28))
    clock.set(local(14, 32))
    # часы подменные и прыгают вперед: секундный тик принял бы это за сон компьютера
    window.timer_controller._ticker.stop()
    window.timer_controller._ticker.timeout.disconnect()
    window.timer_controller.refresh()
    window.show_section("today")
    actions = IdleActions(tt, window.timer_controller, lambda: window)

    def single():
        return IdleDialog(window, info, clock.now(), TZ, local(13, 15))

    def partial():
        dialog = PartialDialog(window, info, TZ)
        dialog.time.set_value("14:20")
        dialog._on_time("14:20")
        return dialog

    def other():
        return OtherTaskDialog(window, info, actions.task_options(info), TZ)

    shots = [("p2_04_idle_impl.png", single, ThemeMode.LIGHT),
             ("p2_04_idle_impl_dark.png", single, ThemeMode.DARK),
             ("p2_04b_idle_partial_impl.png", partial, ThemeMode.LIGHT),
             ("p2_04g_idle_other_task_impl.png", other, ThemeMode.LIGHT)]  # fmt: skip

    for name, factory, mode in shots:
        theme().set_mode(mode)
        QApplication.processEvents()
        compose(window, factory()).save(str(OUT / name))
        print(OUT / name)

    # 04в: два отсутствия подряд
    clock.set(local(14, 50))
    second = tt.idle.went_idle(local(14, 40), task.id, IdleMode.ASK)
    second_info = tt.idle.came_back(second, local(14, 52))
    clock.set(local(14, 55))
    theme().set_mode(ThemeMode.LIGHT)
    multi = MultiIdleDialog(window, [info, second_info], TZ, actions.ask_detail)
    multi.rows[0].set_answer(None)
    compose(window, multi).save(str(OUT / "p2_04v_idle_several_impl.png"))
    print(OUT / "p2_04v_idle_several_impl.png")
    theme().set_mode(ThemeMode.SYSTEM)
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
