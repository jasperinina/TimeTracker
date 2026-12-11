"""Сквозной сценарий работы программы для отчета: одни данные от создания проекта
до повторного открытия истории. Снимки — реализованное приложение (не макеты Figma).

Сценарий (вт 10 ноября 2026, часы подменные, временная БД с миграциями):
1) 09:50 – в разделе «Проекты» создается проект «Редизайн сайта» и задачи;
2) 10:00 – таймер запускается по задаче «Макет главной»;
3) 11:05–11:28 – нет ввода с клавиатуры и мыши: контроллер таймера опрашивает
   источник простоя (подменный FakeIdleSource вместо GetLastInputInfo) и после порога
   10 мин отмечает интервал как спорный; при возвращении открывается вопрос;
4) пользователь отвечает «Частично»: работа до 11:20, остальное – перерыв;
5) записи и итоги дня пересчитываются; в 12:30 таймер остановлен;
6) окно закрывается, приложение открывается заново над той же БД – раздел «История».

Диалоги открываются через подменный exec (как в автотестах), действия и расчеты –
настоящие. Таблица записей до и после ответа пишется в scenario.json.

Запуск: QT_QPA_PLATFORM=offscreen .venv/bin/python docs/denis/report/scenario_screens.py \
    [путь к Inter.ttf]
"""

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QFontDatabase, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from app.core.db import init_db  # noqa: E402
from app.core.main_window import MainWindow  # noqa: E402
from app.core.ui.theme import ThemeMode, theme  # noqa: E402
from app.timetracking.clock import FakeClock  # noqa: E402
from app.timetracking.formatting import format_duration  # noqa: E402
from app.timetracking.idle import FakeIdleSource  # noqa: E402
from app.timetracking.intervals import day_period  # noqa: E402
from app.timetracking.ui.idle_dialog import Choice, IdleDialog, PartialDialog  # noqa: E402
from app.timetracking.ui.projects.dialogs import ProjectDialog, TaskDialog  # noqa: E402

OUT = Path(__file__).resolve().parent
TZ = datetime.now().astimezone().tzinfo
SIZE = (1280, 800)


def local(hour: int, minute: int) -> datetime:
    return datetime(2026, 11, 10, hour, minute, tzinfo=TZ)


def settle() -> None:
    for _ in range(3):
        QApplication.processEvents()


def compose(window, dialog: QDialog) -> QPixmap:
    """Окно с открытым модальным диалогом (затемнение рисует сам диалог)."""
    dialog.setGeometry(window.geometry())
    dialog.show()
    settle()
    base = window.grab()
    painter = QPainter(base)
    painter.drawPixmap(0, 0, dialog.grab())
    painter.end()
    return base


def save(pixmap: QPixmap, name: str) -> None:
    pixmap.save(str(OUT / name))
    print(OUT / name)


def make_window(session_factory, clock, source):
    window = MainWindow(session_factory, clock)
    window.resize(*SIZE)
    # подменные часы прыгают вперед: секундный тик принял бы это за сон компьютера
    controller = window.timer_controller
    controller._ticker.stop()
    controller._ticker.timeout.disconnect()
    controller._idle_source = source
    window.show()
    settle()
    return window


TASK_NAMES: dict[int, str] = {}


def entries(tt) -> list[dict]:
    rows = []
    for e in tt.entries.in_period(day_period(local(12, 0).date(), TZ)):
        rows.append({
            "id": e.id,
            "task": TASK_NAMES.get(e.task_id, str(e.task_id)),
            "start": e.started_at.astimezone(TZ).strftime("%H:%M"),
            "end": e.ended_at.astimezone(TZ).strftime("%H:%M") if e.ended_at else "идет",
            "source": e.source.value,
        })
    return rows


def day_totals(tt) -> dict:
    s = tt.days.summary(local(12, 0).date(), TZ)
    return {"tracked": format_duration(s.tracked_seconds),
            "disputed": format_duration(s.disputed_seconds)}


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    if len(sys.argv) > 1:
        assert QFontDatabase.addApplicationFont(sys.argv[1]) >= 0, sys.argv[1]
    theme().install(app)
    theme().set_mode(ThemeMode.LIGHT)
    db = Path(tempfile.mkdtemp(prefix="tt-scenario-")) / "scenario.db"
    session_factory = init_db(db)
    clock = FakeClock(local(9, 50))
    source = FakeIdleSource(0)
    window = make_window(session_factory, clock, source)
    tt = window.timetracking
    log: dict = {}

    # 1. Проект и задачи через диалоги раздела «Проекты»
    window.show_section("projects")
    projects = window.projects
    shots = {}

    def project_dialog(dialog: ProjectDialog):
        dialog.name.set_value("Редизайн сайта")
        dialog.client.set_value("Студия «Север»")
        dialog.plan.set_value("40")
        dialog.description.set_value("Новый дизайн и верстка корпоративного сайта")
        shots["s1"] = compose(window, dialog)
        dialog.submit()
        return dialog.result()

    tasks = iter([("Макет главной", "16"), ("Созвоны с клиентом", "")])

    def task_dialog(dialog: TaskDialog):
        name, plan = next(tasks)
        dialog.name.set_value(name)
        dialog.plan.set_value(plan)
        dialog.submit()
        return dialog.result()

    def script(dialog):
        if isinstance(dialog, ProjectDialog):
            return project_dialog(dialog)
        if isinstance(dialog, TaskDialog):
            return task_dialog(dialog)
        return QDialog.DialogCode.Rejected

    projects.actions.open_dialog = script
    projects.actions.create_project()
    settle()
    save(shots["s1"], "scn_01_new_project.png")
    project = tt.projects.summary(projects.detail_page.project_id)
    projects.actions.create_task(project)
    projects.actions.create_task(project)
    for t in tt.tasks.search("Редизайн"):
        TASK_NAMES[t.id] = t.name
    task = next(t for t in tt.tasks.search("Макет"))

    # 2. Старт таймера и панель трея
    clock.set(local(10, 0))
    window.timer_controller.start(task.id)
    clock.set(local(10, 42))
    window.timer_controller.refresh()
    window.timer_controller.tick.emit()
    projects.refresh()
    settle()
    save(window.grab(), "scn_02_project.png")
    panel = window.tray_panel
    panel.show_near(QRect(900, 0, 24, 24))
    panel.search.setText("Созвон")
    settle()
    save(panel.grab(), "scn_03_tray.png")
    panel.hide()

    # 3. Бездействие: последний ввод 11:05, опрос в 11:15 — порог 10 мин превышен
    window.show_section("today")
    clock.set(local(11, 15))
    source.set(600)
    window.timer_controller.poll_idle()
    log["went_idle"] = "11:05 (обнаружено в 11:15)"

    # 4. Возвращение в 11:28: вопрос «Вас не было 23 минуты», ответ «Частично»
    def idle_script(dialog):
        if isinstance(dialog, IdleDialog):
            log["before"] = {"entries": entries(tt), "totals": day_totals(tt)}
            window.today.refresh()
            save(compose(window, dialog), "scn_04_idle.png")
            dialog.choose(Choice.PARTIAL)
            return dialog.result()
        if isinstance(dialog, PartialDialog):
            dialog.time.set_value("11:20")
            dialog._on_time("11:20")
            save(compose(window, dialog), "scn_05_partial.png")
            dialog.submit()
            return dialog.result()
        return QDialog.DialogCode.Rejected

    window.idle_actions.open_dialog = idle_script
    clock.set(local(11, 28))
    window.timer_controller.tick.emit()
    source.set(0)
    window.timer_controller.poll_idle()
    log["after"] = {"entries": entries(tt), "totals": day_totals(tt)}

    # 5. Работа продолжается; 12:30 — итоги дня, таймер остановлен
    clock.set(local(12, 30))
    window.timer_controller.tick.emit()
    window.timer_controller.stop()
    window.show_section("today")
    settle()
    save(window.grab(), "scn_06_today.png")
    log["stopped"] = {"entries": entries(tt), "totals": day_totals(tt)}

    # 6. Приложение закрыто и открыто заново над той же БД
    window.close()
    window.deleteLater()
    settle()
    clock.set(local(12, 35))
    reopened = make_window(init_db(db), clock, FakeIdleSource(0))
    reopened.show_section("history")
    settle()
    save(reopened.grab(), "scn_07_history.png")
    log["reopened"] = {"entries": entries(reopened.timetracking),
                       "totals": day_totals(reopened.timetracking)}
    (OUT / "scenario.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    reopened.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
