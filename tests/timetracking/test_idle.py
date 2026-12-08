"""Бездействие: определение простоя, настройки, ответы и спорное в итоге дня (ФТ-8, 9)."""

import sys
from datetime import UTC, timedelta

import pytest

from app.timetracking.clock import FakeClock
from app.timetracking.day import DayService
from app.timetracking.errors import DayLockedError, TimerStateError, ValidationError
from app.timetracking.history import HistoryService
from app.timetracking.idle import (
    DEFAULT_THRESHOLD_S,
    CameBack,
    FakeIdleSource,
    IdleDetector,
    IdleMode,
    IdleService,
    IdleSettings,
    NullIdleSource,
    WentIdle,
    WindowsIdleSource,
)
from app.timetracking.models import IdlePeriod, IdleResolution, TimeEntry
from app.timetracking.module import TimeTracking
from app.timetracking.timer import TimerState
from tests.timetracking.conftest import T0, at


@pytest.fixture
def idle(session_factory, clock, events, timer):
    return IdleService(session_factory, clock, events, lambda: UTC, on_entries_changed=timer.sync)


@pytest.fixture
def days(session_factory, clock):
    return DayService(session_factory, clock)


def all_entries(session_factory):
    from sqlalchemy import select

    with session_factory() as session:
        return [
            (e.task_id, e.started_at, e.ended_at)
            for e in session.scalars(select(TimeEntry).order_by(TimeEntry.started_at))
        ]


def tracked(days, clock):
    return days.summary(clock.now().date(), UTC).tracked_seconds


def away(idle, timer, clock, task, since, back, now):
    """Таймер шел с 9:00, пользователь отошел в since и вернулся в back; сейчас now."""
    clock.set(since)
    period_id = idle.went_idle(since, task.id, IdleMode.ASK)
    clock.set(now)
    idle.came_back(period_id, back)
    return period_id


# --- определение простоя ---


def test_detector_goes_idle_at_threshold_and_comes_back():
    detector = IdleDetector(600)
    assert detector.observe(at(9, 9) + timedelta(seconds=59), 599) is None
    event = detector.observe(at(9, 10), 600)
    assert event == WentIdle(at(9, 0), at(9, 10))
    assert detector.is_idle
    # пока ввода нет, повторных событий нет (расхождение часов до 2 с не считается вводом)
    assert detector.observe(at(9, 20), 1201) is None
    back = detector.observe(at(9, 23) + timedelta(seconds=5), 5)
    assert back == CameBack(at(9, 0), at(9, 23))
    assert back.seconds == 23 * 60
    assert not detector.is_idle


def test_detector_ignores_unknown_idle():
    detector = IdleDetector(30)
    assert detector.observe(at(9, 0), None) is None
    assert not detector.is_idle


def test_detector_came_back_now():
    detector = IdleDetector(60)
    assert detector.came_back_now(at(9, 5)) is None
    detector.observe(at(9, 1), 60)
    assert detector.came_back_now(at(9, 5)) == CameBack(at(9, 0), at(9, 5))


def test_null_source_and_module_defaults(session_factory, clock):
    assert NullIdleSource().idle_seconds() is None
    # с подменными часами реальный простой не используется
    assert isinstance(TimeTracking(session_factory, clock).idle_source, NullIdleSource)
    source = FakeIdleSource(5)
    assert TimeTracking(session_factory, clock, idle_source=source).idle_source is source


@pytest.mark.skipif(sys.platform != "win32", reason="GetLastInputInfo есть только в Windows")
def test_windows_source_reports_idle_seconds():
    seconds = WindowsIdleSource().idle_seconds()
    assert seconds is not None and 0 <= seconds < 49.7 * 24 * 3600


# --- настройки ---


def test_settings_default_and_saved(idle):
    assert idle.settings() == IdleSettings(DEFAULT_THRESHOLD_S, IdleMode.ASK)
    assert DEFAULT_THRESHOLD_S == 600
    idle.save_settings(IdleSettings(300, IdleMode.AUTO_PAUSE))
    assert idle.settings() == IdleSettings(300, IdleMode.AUTO_PAUSE)


def test_settings_validation(idle, session_factory):
    with pytest.raises(ValidationError):
        IdleSettings(10)
    from app.core.models import AppSetting

    with session_factory.begin() as session:
        session.merge(AppSetting(key="tt.idle.mode", value="что-то"))
    assert idle.settings() == IdleSettings()  # испорченное значение — по умолчанию


# --- ход бездействия ---


def test_went_idle_creates_disputed_interval_and_emits(qtbot, idle, events, timer, task, clock):
    timer.start(task.id)
    clock.set(at(9, 30))
    with qtbot.waitSignal(events.idle_detected) as signal:
        period_id = idle.went_idle(at(9, 20), task.id, IdleMode.ASK)
    assert signal.args == [600]
    pending = idle.pending()
    assert [p.id for p in pending] == [period_id]
    assert pending[0].ended_at is None and pending[0].task_name == "Макет главной"

    clock.set(at(9, 45))
    info = idle.came_back(period_id, at(9, 43))
    assert info.ended_at == at(9, 43)
    assert info.seconds(clock.now()) == 23 * 60


def test_auto_pause_period_is_not_disputed(idle, timer, task, clock):
    timer.start(task.id)
    clock.set(at(9, 30))
    period_id = idle.went_idle(at(9, 20), task.id, IdleMode.AUTO_PAUSE)
    assert idle.pending() == []
    assert idle.get(period_id).resolution is IdleResolution.AUTO_PAUSE


def test_pause_idle_closes_entry_at_last_input(timer, task, clock, session_factory):
    timer.start(task.id)
    clock.set(at(9, 30))
    status = timer.pause_idle(at(9, 20))
    assert status.state is TimerState.PAUSED
    assert all_entries(session_factory) == [(task.id, at(9), at(9, 20))]


def test_pause_idle_without_activity_drops_entry(timer, task, clock, session_factory):
    timer.start(task.id, started_at=at(8, 50))
    clock.set(at(9, 30))
    timer.pause_idle(at(8, 40))
    assert all_entries(session_factory) == []
    assert timer.state is TimerState.PAUSED


def test_discard_unfinished(idle, task, clock):
    clock.set(at(9, 30))
    finished = idle.went_idle(at(9, 10), task.id, IdleMode.ASK)
    idle.came_back(finished, at(9, 25))
    idle.went_idle(at(9, 26), task.id, IdleMode.ASK)
    assert idle.discard_unfinished() == 1
    assert [p.id for p in idle.pending()] == [finished]


# --- ответы ---


def test_work_keeps_entries(idle, timer, task, clock, session_factory, days):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    assert tracked(days, clock) == (60 + 7) * 60  # 23 мин спорные
    idle.resolve(period_id, IdleResolution.WORK)
    assert all_entries(session_factory) == [(task.id, at(9), None)]
    assert tracked(days, clock) == 90 * 60
    assert idle.pending() == []


def test_break_cuts_running_entry(idle, timer, task, clock, session_factory, days):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    idle.resolve(period_id, IdleResolution.BREAK)

    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 5)),
        (task.id, at(10, 28), None),
    ]
    status = timer.status()  # таймер перечитал открытую запись
    assert status.state is TimerState.RUNNING and status.started_at == at(10, 28)
    assert tracked(days, clock) == (65 + 2) * 60
    stored = idle.get(period_id)
    assert stored.resolution is IdleResolution.BREAK and stored.resolved_at == at(10, 30)
    # дальше таймер работает как обычно
    clock.set(at(11))
    timer.stop()
    assert all_entries(session_factory)[-1] == (task.id, at(10, 28), at(11))


def test_partial_counts_beginning(idle, timer, task, clock, session_factory):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    idle.resolve(period_id, IdleResolution.PARTIAL, split_at=at(10, 20))
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 20)),
        (task.id, at(10, 28), None),
    ]
    assert idle.get(period_id).split_at == at(10, 20)


def test_partial_requires_moment_inside(idle, timer, task, clock):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    for moment in (None, at(10, 5), at(10, 28), at(11)):
        with pytest.raises(ValidationError):
            idle.resolve(period_id, IdleResolution.PARTIAL, split_at=moment)
    assert [p.id for p in idle.pending()] == [period_id]


def test_other_task_reassigns_interval(idle, timer, task, other_task, clock, session_factory, days):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    idle.resolve(period_id, IdleResolution.OTHER_TASK, target_task_id=other_task.id)
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 5)),
        (other_task.id, at(10, 5), at(10, 28)),
        (task.id, at(10, 28), None),
    ]
    summary = days.summary(clock.now().date(), UTC)
    assert summary.tracked_seconds == 90 * 60  # итог дня не изменился
    assert summary.task_seconds[other_task.id] == 23 * 60


def test_other_task_part_keeps_rest(idle, timer, task, other_task, clock, session_factory):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    idle.resolve(
        period_id, IdleResolution.OTHER_TASK, split_at=at(10, 15), target_task_id=other_task.id
    )
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 5)),
        (other_task.id, at(10, 5), at(10, 15)),
        (task.id, at(10, 15), None),
    ]


def test_other_task_needs_task(idle, timer, task, clock):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    with pytest.raises(ValidationError):
        idle.resolve(period_id, IdleResolution.OTHER_TASK)


def test_break_later_on_closed_entries(idle, timer, task, other_task, clock, session_factory):
    """«Решить позже», затем пользователь сменил задачу и остановил таймер;
    ответ дан потом — интервал вырезается из закрытых записей."""
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 0), at(10, 30), at(10, 40))
    timer.start(other_task.id)
    clock.set(at(11))
    timer.stop()
    idle.resolve(period_id, IdleResolution.BREAK)
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 0)),
        (task.id, at(10, 30), at(10, 40)),
        (other_task.id, at(10, 40), at(11)),
    ]
    assert timer.status().state is TimerState.STOPPED


def test_break_removes_whole_entry_inside(idle, task, other_task, clock, entries, session_factory):
    from app.timetracking.entries import EntryDraft

    clock.set(at(12))
    entries.add(EntryDraft(task.id, at(9), at(10)))
    entries.add(EntryDraft(other_task.id, at(10), at(10, 10)))
    entries.add(EntryDraft(task.id, at(10, 10), at(11)))
    period_id = idle.went_idle(at(9, 50), task.id, IdleMode.ASK)
    idle.came_back(period_id, at(10, 20))
    idle.resolve(period_id, IdleResolution.BREAK)
    assert all_entries(session_factory) == [
        (task.id, at(9), at(9, 50)),
        (task.id, at(10, 20), at(11)),
    ]


def test_cannot_answer_twice_or_before_return(idle, timer, task, clock):
    timer.start(task.id)
    clock.set(at(10, 30))
    period_id = idle.went_idle(at(10, 5), task.id, IdleMode.ASK)
    with pytest.raises(TimerStateError):
        idle.resolve(period_id, IdleResolution.WORK)
    idle.came_back(period_id, at(10, 28))
    idle.resolve(period_id, IdleResolution.WORK)
    with pytest.raises(TimerStateError):
        idle.resolve(period_id, IdleResolution.BREAK)


def test_confirmed_day_is_not_changed(session_factory, task):
    from app.timetracking.entries import EntryDraft, EntryService

    clock = FakeClock(at(9, 0, day=11))
    draft = EntryDraft(task.id, at(9, day=10), at(11, day=10))
    EntryService(session_factory, clock, lambda: UTC).add(draft)
    idle = IdleService(session_factory, clock, tz=lambda: UTC)
    period_id = idle.went_idle(at(9, 30, day=10), task.id, IdleMode.ASK)
    idle.came_back(period_id, at(10, day=10))
    HistoryService(session_factory, clock, lambda: UTC).confirm_day(at(9, day=10).date())
    with pytest.raises(DayLockedError):
        idle.resolve(period_id, IdleResolution.BREAK)
    assert [p.id for p in idle.pending()] == [period_id]
    # «Это была работа» записи не меняет — ее можно отметить и в подтвержденном дне
    idle.resolve(period_id, IdleResolution.WORK)


# --- итог дня ---


def test_day_summary_shows_disputed(idle, timer, task, clock, days):
    timer.start(task.id)
    clock.set(at(10, 5))
    period_id = idle.went_idle(at(10, 5), task.id, IdleMode.ASK)
    clock.set(at(10, 20))
    summary = days.summary(clock.now().date(), UTC)
    # пока пользователь не вернулся, спорное растет до текущего момента
    assert summary.disputed_seconds == 15 * 60
    assert summary.tracked_seconds == 65 * 60
    assert [s.idle_id for s in summary.disputed] == [period_id]
    assert summary.disputed[0].is_running
    assert summary.gaps == []  # спорное — не пропуск
    assert summary.projects[0].seconds == 65 * 60
    assert summary.last_end == at(10, 20)
    assert [i.id for i in summary.idle] == [period_id]


def test_history_day_excludes_disputed(idle, timer, task, clock, session_factory):
    timer.start(task.id)
    away(idle, timer, clock, task, at(10, 0), at(10, 30), at(11))
    timer.stop()
    review = HistoryService(session_factory, clock, lambda: UTC).day(T0.date())
    assert review.tracked_seconds == 90 * 60
    assert sum(s.seconds for s in review.disputed) == 30 * 60


def test_resolution_is_stored(session_factory, idle, timer, task, clock):
    timer.start(task.id)
    period_id = away(idle, timer, clock, task, at(10, 5), at(10, 28), at(10, 30))
    idle.resolve(period_id, IdleResolution.BREAK)
    with session_factory() as session:
        stored = session.get(IdlePeriod, period_id)
        assert (stored.started_at, stored.ended_at) == (at(10, 5), at(10, 28))
        assert stored.task_id == task.id and not stored.is_pending
