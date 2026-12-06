"""История: синтетические данные во временной БД, без реальных ограничений."""

import gc
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.core.db import init_db
from app.core.main_window import MainWindow
from app.core.ui.theme import ThemeMode, theme
from app.focus.blocker.base import MemoryBlocker
from app.focus.domain.models import EndReason, FocusSession, Mode, SessionStatus
from app.focus.domain.profiles import ProfileService
from app.focus.domain.sessions import SessionService
from app.focus.ui.section import FocusSection
from app.timetracking.clock import FakeClock

app = QApplication([])
theme().install(app)
out = Path(__file__).resolve().parents[2] / "drafts" / "qa"
with TemporaryDirectory() as scratch:
    factory = init_db(Path(scratch) / "history.db")
    window = MainWindow(factory, FakeClock(datetime(2026, 12, 4, 9, tzinfo=UTC)))
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    section = FocusSection(ProfileService(factory), sessions=SessionService(factory, MemoryBlocker()))
    window.pages.addWidget(section)
    window.page_by_section["focus"] = section
    window.sidebar.select("focus")
    section.tabs.setCurrentIndex(2)
    window.show()

    def grab(name, width, height, mode):
        window.resize(width, height)
        theme().set_mode(mode)
        for _ in range(5):
            app.processEvents()
        image = window.grab()
        assert image.save(str(out / f"{name}.png"))
        print(name, window.width(), window.height())

    grab("focus-history-empty-1024", 1024, 680, ThemeMode.LIGHT)
    # Только образцы отображения, не результаты настоящих сессий.
    samples = [
        ("Работа с макетами", 1500, EndReason.COMPLETED, False),
        ("Учёба", 75, EndReason.EARLY_SOFT, False),
        ("Чтение и подготовка материалов", 3661, EndReason.RECOVERED, False),
        ("Проверка профиля", 0, EndReason.EARLY_SOFT, True),
        ("Длинное название профиля для проверки переноса строк в небольшой ширине окна", 28800,
         EndReason.COMPLETED, False),
    ]
    start = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
    with factory.begin() as db:
        for index, (name, seconds, reason, simulated) in enumerate(samples):
            started = start - timedelta(days=index)
            db.add(FocusSession(
                profile_name=name, profile_snapshot={"simulated": simulated}, mode=Mode.SOFT,
                status=SessionStatus.FINISHED, started_at=started,
                planned_end_at=started + timedelta(minutes=25),
                ended_at=started + timedelta(seconds=seconds), end_reason=reason,
            ))
    section.history_view.refresh()
    grab("focus-history-1024", 1024, 680, ThemeMode.LIGHT)
    grab("focus-history-1280", 1280, 800, ThemeMode.LIGHT)
    grab("focus-history-dark-1024", 1024, 680, ThemeMode.DARK)
    window.tray.hide()
    window.close()
    factory.kw["bind"].dispose()
    gc.collect()
