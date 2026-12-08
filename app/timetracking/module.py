"""Точка сборки подсистемы учета времени: все сервисы над одной БД и одними часами."""

from sqlalchemy.orm import sessionmaker

from app.core.events import TimerEvents
from app.timetracking.clock import Clock, SystemClock
from app.timetracking.day import DayService
from app.timetracking.entries import EntryService
from app.timetracking.history import HistoryService
from app.timetracking.idle import IdleService, IdleSource, NullIdleSource, system_idle_source
from app.timetracking.intervals import TzProvider
from app.timetracking.projects import ProjectService, TaskService
from app.timetracking.timer import TimerService


class TimeTracking:
    def __init__(
        self,
        session_factory: sessionmaker,
        clock: Clock | None = None,
        events: TimerEvents | None = None,
        tz: TzProvider = lambda: None,
        idle_source: IdleSource | None = None,
    ) -> None:
        self.clock = clock or SystemClock()
        self.tz = tz  # часовой пояс пользователя; None — пояс системы
        self.timer = TimerService(session_factory, self.clock, events)
        self.entries = EntryService(session_factory, self.clock, tz)
        self.projects = ProjectService(session_factory, self.clock)
        self.tasks = TaskService(session_factory, self.clock)
        self.days = DayService(session_factory, self.clock)
        self.history = HistoryService(session_factory, self.clock, tz)
        self.idle = IdleService(
            session_factory, self.clock, events, tz, on_entries_changed=self.timer.sync
        )
        # Простой берется из системы только вместе с системными часами: с подменными
        # часами (тесты, демонстрация) реальный ввод с ПК не имеет смысла
        if idle_source is None:
            idle_source = system_idle_source() if clock is None else NullIdleSource()
        self.idle_source = idle_source
