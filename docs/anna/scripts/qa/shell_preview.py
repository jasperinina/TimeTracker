"""Подключённый раздел: временная БД, MemoryBlocker, без системных ограничений."""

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
from app.focus.domain.errors import BlockerError
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.domain.sessions import SessionService
from app.focus.startup import prepare_focus
from app.timetracking.clock import FakeClock


class Backend(MemoryBlocker):
    fail_clear = False

    def clear(self):
        if self.fail_clear:
            raise BlockerError("Нет доступа к hosts. Запустите TimeTracker от имени администратора")
        super().clear()


app = QApplication([])
theme().install(app)
theme().set_mode(ThemeMode.LIGHT)
out = Path(__file__).resolve().parents[2] / "drafts" / "qa"

with TemporaryDirectory() as scratch:
    factory = init_db(Path(scratch) / "shell.db")
    profiles = ProfileService(factory)
    profile = profiles.create(ProfileDraft("Работа с макетами", 25, sites=("example.com",)))
    clock = FakeClock(datetime(2026, 12, 4, 9, tzinfo=UTC))
    backend = Backend()
    service = SessionService(factory, backend, clock.now)
    old = service.start(service.preview(profile.id))
    clock.advance(seconds=75)

    def build(startup):
        window = MainWindow(factory, clock, focus=startup)
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        window.resize(1024, 680)
        window.focus_section.open_dialog = lambda d: QDialog.DialogCode.Accepted
        window.sidebar.select("focus")
        window.show()
        return window

    def grab(window, name):
        for _ in range(5):
            app.processEvents()
        assert window.grab().save(str(out / f"{name}.png"))
        print(name, window.width(), window.height())

    startup = prepare_focus(factory, blocker=backend, now=clock.now)
    window = build(startup)
    window.focus_tabs.setCurrentIndex(2)
    grab(window, "focus-shell-recovered-1024")
    window.focus_section.start_profile(profile.id)
    window.focus_section.session_controller.timer.stop()
    grab(window, "focus-shell-active-1024")
    assert window.close()

    service.start(service.preview(profile.id))
    backend.fail_clear = True
    failed_startup = prepare_focus(factory, blocker=backend, now=clock.now)
    failed_window = build(failed_startup)
    grab(failed_window, "focus-shell-recovery-error-1024")
    theme().set_mode(ThemeMode.DARK)
    grab(failed_window, "focus-shell-recovery-error-dark-1024")
    backend.fail_clear = False
    failed_window.focus_section.recovery_retry.click()
    assert service.active() is None
    assert failed_window.close()
    factory.kw["bind"].dispose()
    gc.collect()
