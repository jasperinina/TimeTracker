"""Проверка экрана белых сайтов на временной БД, без включения ограничений."""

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
out = Path(__file__).resolve().parents[2] / "drafts/qa"
out.mkdir(parents=True, exist_ok=True)
with TemporaryDirectory() as scratch:
    factory = init_db(Path(scratch) / "sites.db")
    profiles = ProfileService(factory)
    profile = profiles.create(ProfileDraft(
        "Учёба", 25, sites=("example.com", "docs.python.org"), site_mode=ListMode.WHITE,
    ))
    clock = FakeClock(datetime(2026, 12, 6, 12, tzinfo=UTC))
    sessions = SessionService(factory, MemoryBlocker(), clock.now)
    window = MainWindow(factory, clock, focus=FocusStartup(sessions))
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    section = window.focus_section
    section.open_dialog = lambda d: QDialog.DialogCode.Accepted
    window.sidebar.select("focus")
    window.resize(1024, 680)
    theme().set_mode(ThemeMode.LIGHT)
    window.show()
    section.edit_profile(profile.id)

    def grab(name):
        for _ in range(5):
            app.processEvents()
        assert window.grab().save(str(out / f"{name}.png"))
        print(name)

    grab("focus-sites-white-editor-1024")
    window.resize(1280, 800)
    theme().set_mode(ThemeMode.DARK)
    grab("focus-sites-white-editor-dark-1280")
    section.show_list()
    window.resize(1024, 680)
    theme().set_mode(ThemeMode.LIGHT)
    dialog = StartSessionDialog(window, sessions.preview(profile.id), clock.now(), False)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.show()
    for _ in range(5):
        app.processEvents()
    assert dialog.grab().save(str(out / "focus-sites-white-preview-1024.png"))
    dialog.reject()
    assert window.close()
    factory.kw["bind"].dispose()
    gc.collect()
