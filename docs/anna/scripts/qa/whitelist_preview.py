"""Белый список программ: временная БД и явная симуляция, без ограничений ОС."""

import gc
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

from app.core.db import init_db
from app.core.main_window import MainWindow
from app.core.ui.theme import ThemeMode, theme
from app.focus.blocker.base import MemoryBlocker
from app.focus.domain.models import ListMode
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.domain.sessions import SessionService
from app.focus.startup import FocusStartup
from app.focus.ui.sessions import StartSessionDialog
from app.timetracking.clock import FakeClock

app = QApplication([])
theme().install(app)
theme().set_mode(ThemeMode.LIGHT)
out = Path(__file__).resolve().parents[2] / "drafts" / "qa"
with TemporaryDirectory() as scratch:
    factory = init_db(Path(scratch) / "white-preview.db")
    profiles = ProfileService(factory)
    profile = profiles.create(ProfileDraft(
        "Работа над проектом", 25, sites=("example.com",),
        apps=(r"C:\Apps\Editor\Editor.exe", r"C:\Program Files\Browser\Browser.exe"),
        app_mode=ListMode.WHITE,
    ))
    clock = FakeClock(datetime(2026, 12, 4, 9, tzinfo=UTC))
    sessions = SessionService(factory, MemoryBlocker(), clock.now)
    window = MainWindow(factory, clock, focus=FocusStartup(sessions))
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    window.focus_section.open_dialog = lambda d: QDialog.DialogCode.Accepted
    window.sidebar.select("focus")
    window.show()
    section = window.focus_section

    def grab(name, mode=ThemeMode.LIGHT, width=1024, height=680):
        window.resize(width, height)
        theme().set_mode(mode)
        for _ in range(5):
            app.processEvents()
        assert window.grab().save(str(out / f"{name}.png"))
        print(name, window.width(), window.height())

    grab("focus-white-list-1024")
    section.edit_profile(profile.id)
    grab("focus-white-editor-1024")
    grab("focus-white-editor-dark-1280", ThemeMode.DARK, 1280, 800)
    section.show_list()
    theme().set_mode(ThemeMode.LIGHT)
    window.resize(1024, 680)
    dialog = StartSessionDialog(window, sessions.preview(profile.id), clock.now(), False)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.show()
    for _ in range(5):
        app.processEvents()
    assert dialog.grab().save(str(out / "focus-white-start-real-1024.png"))
    dialog.reject()
    section.start_profile(profile.id)
    section.session_controller.timer.stop()
    grab("focus-white-active-1024")
    assert window.close()
    factory.kw["bind"].dispose()
    gc.collect()
