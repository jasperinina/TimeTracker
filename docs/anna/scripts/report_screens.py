"""Скриншоты раздела «Фокус» для итогового отчета Григорьевой А.

Окно 1024×680, временная БД с демо-профилями, блокировщик в памяти: системные
ограничения не включаются, hosts и процессы не меняются. Шрифт Inter можно передать
путем к файлу .ttf первым аргументом, если он не установлен в системе.
Результат: docs/anna/drafts/report/impl_*.png.

Запуск из корня проекта: .venv/bin/python docs/anna/scripts/report_screens.py [Inter.ttf]
"""

import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFontDatabase, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from app.core.db import init_db  # noqa: E402
from app.core.main_window import MainWindow  # noqa: E402
from app.core.ui.theme import ThemeMode, theme  # noqa: E402
from app.focus.blocker.base import MemoryBlocker  # noqa: E402
from app.focus.domain.models import ListMode  # noqa: E402
from app.focus.domain.profiles import ProfileDraft, ProfileService  # noqa: E402
from app.focus.domain.sessions import SessionService  # noqa: E402
from app.focus.startup import FocusStartup  # noqa: E402
from app.focus.ui.sessions import StartSessionDialog, StopSessionDialog  # noqa: E402
from app.timetracking.clock import FakeClock  # noqa: E402

OUT = ROOT / "docs" / "anna" / "drafts" / "report"
TZ = datetime.now().astimezone().tzinfo
FIGMA = r"C:\Program Files\Figma\Figma.exe"
CODE = r"C:\Program Files\Microsoft VS Code\Code.exe"
TELEGRAM = r"C:\Users\anna\AppData\Roaming\Telegram Desktop\Telegram.exe"
STEAM = r"C:\Program Files (x86)\Steam\steam.exe"


class ScreenBlocker(MemoryBlocker):
    """Правила только в памяти, но экраны выглядят как при обычном запуске."""

    simulated = False


def local(day: int, hour: int, minute: int) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def settle() -> None:
    for _ in range(6):
        QApplication.processEvents()


def compose(window: MainWindow, dialog) -> QPixmap:
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.setGeometry(window.geometry())
    dialog.show()
    settle()
    base = window.grab()
    painter = QPainter(base)
    painter.drawPixmap(0, 0, dialog.grab())
    painter.end()
    dialog.hide()
    return base


def save(pixmap: QPixmap, name: str) -> None:
    path = OUT / name
    assert pixmap.save(str(path))
    print(path)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    if len(sys.argv) > 1:
        assert QFontDatabase.addApplicationFont(sys.argv[1]) >= 0, sys.argv[1]
    theme().install(app)
    theme().set_mode(ThemeMode.LIGHT)
    factory = init_db(Path(tempfile.mkdtemp(prefix="focus-screens-")) / "demo.db")
    profiles = ProfileService(factory)
    deep = profiles.create(
        ProfileDraft(
            "Глубокая работа",
            50,
            sites=("youtube.com", "vk.com", "t.me", "reddit.com"),
            apps=(TELEGRAM, STEAM),
        )
    )
    study = profiles.create(
        ProfileDraft(
            "Изучение документации",
            45,
            sites=("docs.python.org", "doc.qt.io", "github.com"),
            site_mode=ListMode.WHITE,
        )
    )
    design = profiles.create(
        ProfileDraft(
            "Работа с макетами",
            25,
            sites=("figma.com", "fonts.google.com"),
            apps=(FIGMA, CODE),
            site_mode=ListMode.WHITE,
            app_mode=ListMode.WHITE,
        )
    )

    clock = FakeClock(local(7, 10, 0))
    blocker = ScreenBlocker()
    sessions = SessionService(factory, blocker, clock.now)
    # история: по времени, досрочно, после перезапуска
    sessions.start(sessions.preview(deep.id))
    clock.advance(minutes=50, seconds=1)
    sessions.tick()
    clock.set(local(7, 14, 30))
    sessions.start(sessions.preview(study.id))
    clock.advance(minutes=18, seconds=40)
    sessions.stop(sessions.active().id)
    clock.set(local(8, 9, 15))
    sessions.start(sessions.preview(design.id))
    clock.advance(minutes=12, seconds=5)
    sessions.recover()
    clock.set(local(8, 11, 0))

    window = MainWindow(factory, clock, focus=FocusStartup(sessions))
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    window.resize(1024, 680)
    section = window.focus_section
    section.open_dialog = lambda d: QDialog.DialogCode.Accepted
    window.sidebar.select("focus")
    window.show()
    settle()
    save(window.grab(), "impl_profiles.png")

    section.edit_profile(design.id)
    settle()
    save(window.grab(), "impl_editor.png")
    section.show_list()
    settle()

    plan = sessions.preview(deep.id)
    save(compose(window, StartSessionDialog(window, plan, clock.now(), False)), "impl_start.png")

    section.start_profile(study.id)
    section.session_controller.timer.stop()
    clock.advance(minutes=17, seconds=24)
    section.session_controller.refresh()
    settle()
    save(window.grab(), "impl_active.png")
    save(
        compose(window, StopSessionDialog(window, section.session_controller.active)),
        "impl_stop.png",
    )
    theme().set_mode(ThemeMode.DARK)
    settle()
    save(window.grab(), "impl_active_dark.png")
    theme().set_mode(ThemeMode.LIGHT)

    section.stop_session(section.session_controller.active.id)
    section.tabs.setCurrentIndex(2)
    settle()
    save(window.grab(), "impl_history.png")
    theme().set_mode(ThemeMode.SYSTEM)
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
