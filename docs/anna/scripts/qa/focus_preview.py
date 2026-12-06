"""Локальная визуальная проверка на временной БД. В приложение не входит."""

import os
import sys
import gc
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import Qt

from app.core.db import init_db
from app.core.main_window import MainWindow
from app.core.ui.theme import ThemeMode, theme
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.blocker.base import MemoryBlocker
from app.focus.domain.sessions import SessionService
from app.focus.ui.section import FocusSection
from app.focus.ui.sessions import StartSessionDialog, StopSessionDialog, SessionResultDialog
from app.timetracking.clock import FakeClock

app = QApplication([])
theme().install(app)
theme().set_mode(ThemeMode.LIGHT)
out = Path(__file__).resolve().parents[2] / "drafts" / "qa"

with TemporaryDirectory() as scratch:
    factory = init_db(Path(scratch) / "preview.db")
    profiles = ProfileService(factory)
    profile = profiles.create(ProfileDraft(
        "Работа с макетами", 50,
        sites=("vk.com", "youtube.com", "instagram.com"),
        apps=(r"C:\Users\Demo\AppData\Roaming\Telegram Desktop\Telegram.exe",),
    ))
    profiles.create(ProfileDraft("Учёба", 45, sites=("youtube.com",)))
    profiles.create(ProfileDraft("Созвоны", 60, apps=(r"C:\Games\Game.exe",)))
    clock = FakeClock(datetime(2026, 11, 30, 9, tzinfo=UTC))
    window = MainWindow(factory, clock)
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    sessions = SessionService(factory, MemoryBlocker(), clock.now)
    section = FocusSection(profiles, sessions=sessions)
    section.open_dialog = lambda dialog: QDialog.DialogCode.Rejected
    # Только предпросмотр: пример подстановки нового раздела, без правки app/core.
    window.pages.addWidget(section)
    window.page_by_section["focus"] = section
    window.sidebar.select("focus")
    window.show()

    def grab(name):
        for _ in range(4):
            app.processEvents()
        assert window.grab().save(str(out / f"{name}.png"))
        print(name, window.size().width(), window.size().height())

    window.resize(1280, 800)
    grab("focus-list-1280")
    section.edit_profile(profile.id)
    grab("focus-editor-1280")
    window.resize(1024, 680)
    grab("focus-editor-1024")
    section.editor.duration.set_value("4")
    section.editor.save()
    grab("focus-editor-error-1024")
    section.editor.duration.set_value("50")
    section.editor.duration.set_error(None)
    window.resize(1280, 800)
    theme().set_mode(ThemeMode.DARK)
    grab("focus-editor-dark-1280")
    section.show_list()
    grab("focus-list-dark-1280")
    theme().set_mode(ThemeMode.LIGHT)
    window.resize(1024, 680)
    grab("focus-list-1024")

    def grab_dialog(dialog, name):
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dialog.show()
        for _ in range(4):
            app.processEvents()
        assert dialog.grab().save(str(out / f"{name}.png"))
        print(name, dialog.width(), dialog.height())
        dialog.reject()

    plan = sessions.preview(profile.id)
    window.resize(1280, 800)
    grab_dialog(StartSessionDialog(window, plan, sessions.now(), True), "focus-start-1280")
    window.resize(1024, 680)
    grab_dialog(StartSessionDialog(window, plan, sessions.now(), True), "focus-start-1024")
    # Только внешний вид предпросмотра реального режима; WindowsBlocker не создаётся.
    grab_dialog(StartSessionDialog(window, plan, sessions.now(), False), "focus-start-real-1024")
    section.session_controller.start(plan)
    section.session_controller.timer.stop()
    clock.advance(minutes=15)
    section.session_controller.refresh()
    section.session_controller.timer.stop()
    section.tabs.setCurrentIndex(1)
    window.resize(1280, 800)
    grab("focus-active-1280")
    window.resize(1024, 680)
    theme().set_mode(ThemeMode.DARK)
    grab("focus-active-dark-1024")
    theme().set_mode(ThemeMode.LIGHT)
    info = sessions.active()
    grab_dialog(StopSessionDialog(window, info), "focus-stop-1024")
    section.session_controller.stop(info.id)
    grab_dialog(SessionResultDialog(window, sessions.get(info.id), True), "focus-result-1024")
    window.tray.hide()
    window.close()
    factory.kw["bind"].dispose()
    gc.collect()
