"""Бездействие в интерфейсе: опрос простоя контроллером, вопрос «Вас не было N минут»
(П2 · 04 / 04б / 04в / 04г), уведомление после автопаузы и «Спорное» в «Сегодня»."""

from datetime import UTC, timedelta

import pytest
from PySide6.QtWidgets import QDialog

from app.core.events import TimerEvents
from app.timetracking.idle import FakeIdleSource, IdleMode, IdleSettings
from app.timetracking.models import IdleResolution
from app.timetracking.module import TimeTracking
from app.timetracking.timer import TimerService, TimerState
from app.timetracking.ui.controller import IDLE_POLL_MS, TimerController
from app.timetracking.ui.idle_dialog import (
    Choice,
    IdleActions,
    IdleDialog,
    MultiIdleDialog,
    OtherTaskDialog,
    PartialDialog,
    idle_title,
)
from app.timetracking.ui.today.page import TodayPage
from tests.timetracking.conftest import at
from tests.timetracking.test_idle import all_entries

Accepted = QDialog.DialogCode.Accepted
Rejected = QDialog.DialogCode.Rejected


class DialogScript:
    """Подмена exec(): для типа диалога — список действий по очереди."""

    def __init__(self):
        self.handlers = {}
        self.opened = []

    def on(self, dialog_type, *handlers):
        self.handlers[dialog_type] = list(handlers)

    def __call__(self, dialog):
        self.opened.append(dialog)
        queue = self.handlers.get(type(dialog))
        if not queue:
            return Rejected
        handler = queue.pop(0) if len(queue) > 1 else queue[0]
        return handler(dialog)


def choose(choice):
    def handler(dialog):
        dialog.choose(choice)
        return dialog.result()

    return handler


def submit(dialog):
    dialog.submit()
    return dialog.result()


@pytest.fixture
def source():
    return FakeIdleSource(0)


@pytest.fixture
def events():
    return TimerEvents()


@pytest.fixture
def tt(session_factory, clock, events, source):
    return TimeTracking(session_factory, clock, events, tz=lambda: UTC, idle_source=source)


@pytest.fixture
def controller(qtbot, tt, source):
    return TimerController(tt.timer, tt.clock, idle=tt.idle, idle_source=source)


@pytest.fixture
def script():
    return DialogScript()


@pytest.fixture
def toasts():
    return []


@pytest.fixture
def actions(qtbot, tt, controller, script, toasts):
    return IdleActions(
        tt,
        controller,
        lambda: None,
        open_dialog=script,
        show_toast=lambda title, message, buttons: toasts.append((title, message, buttons)),
    )


def go_away(controller, source, clock, idle_from, detected_at):
    """Последний ввод в idle_from, опрос в detected_at."""
    clock.set(detected_at)
    source.set((detected_at - idle_from).total_seconds())
    controller.poll_idle()


def come_back(controller, source, clock, back_at, now):
    clock.set(now)
    source.set((now - back_at).total_seconds())
    controller.poll_idle()


# --- контроллер ---


def test_poll_runs_only_while_timer_runs(controller, task):
    assert not controller._idle_poll.isActive()
    controller.start(task.id)
    assert controller._idle_poll.isActive()
    assert controller._idle_poll.interval() == IDLE_POLL_MS
    controller.stop()
    assert not controller._idle_poll.isActive()


def test_controller_without_source_does_not_poll(qtbot, tt, task):
    controller = TimerController(tt.timer, tt.clock)
    controller.start(task.id)
    assert not controller._idle_poll.isActive()
    controller.poll_idle()  # ничего не делает


def test_ask_mode_detects_and_asks_on_return(qtbot, controller, tt, events, source, clock, task):
    controller.start(task.id)
    with qtbot.waitSignal(controller.idle_started), qtbot.waitSignal(events.idle_detected):
        go_away(controller, source, clock, at(10, 5), at(10, 15))
    pending = tt.idle.pending()
    assert len(pending) == 1 and pending[0].ended_at is None
    assert controller.status.state is TimerState.RUNNING  # таймер идет дальше

    clock.set(at(10, 20))
    source.set(15 * 60)
    controller.poll_idle()  # все еще нет ввода — повторных событий нет
    assert tt.idle.pending()[0].ended_at is None

    with qtbot.waitSignal(controller.idle_returned) as signal:
        come_back(controller, source, clock, at(10, 28), at(10, 28))
    info = signal.args[0]
    assert (info.started_at, info.ended_at) == (at(10, 5), at(10, 28))
    assert idle_title(info.seconds(clock.now())) == "Вас не было 23 минуты"


def test_threshold_comes_from_settings(qtbot, controller, tt, source, clock, task):
    tt.idle.save_settings(IdleSettings(60))
    controller.start(task.id)
    assert controller.idle_detector.threshold_s == 60
    with qtbot.waitSignal(controller.idle_started):
        go_away(controller, source, clock, at(9, 1), at(9, 2))


def test_auto_pause_mode(qtbot, controller, tt, source, clock, task, session_factory):
    tt.idle.save_settings(IdleSettings(600, IdleMode.AUTO_PAUSE))
    controller.start(task.id)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    assert controller.status.state is TimerState.PAUSED
    assert all_entries(session_factory) == [(task.id, at(9), at(10, 5))]
    assert tt.idle.pending() == []
    assert controller._idle_poll.isActive()  # ждем возвращения

    with qtbot.waitSignal(controller.idle_auto_paused) as signal:
        come_back(controller, source, clock, at(10, 28), at(10, 28))
    assert signal.args[0].seconds == 23 * 60
    assert not controller._idle_poll.isActive()


def test_auto_pause_toast_resumes(qtbot, controller, actions, tt, source, clock, task, toasts):
    tt.idle.save_settings(IdleSettings(600, IdleMode.AUTO_PAUSE))
    controller.start(task.id)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    come_back(controller, source, clock, at(10, 28), at(10, 28))
    title, message, buttons = toasts[0]
    assert title == "Учёт на паузе"
    assert message == "Вас не было 23 минуты — таймер остановился в 10:05."
    label, resume = buttons[0]
    assert label == "Продолжить учёт"
    resume()
    assert controller.status.state is TimerState.RUNNING


def test_user_pause_during_idle_counts_as_return(qtbot, controller, tt, source, clock, task):
    controller.start(task.id)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    clock.set(at(10, 20))
    with qtbot.waitSignal(controller.idle_returned) as signal:
        controller.pause()
    assert signal.args[0].ended_at == at(10, 20)


def test_sleep_discards_open_idle(qtbot, controller, tt, source, clock, task):
    controller.start(task.id)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    clock.set(at(11))
    with qtbot.waitSignal(controller.unfinished_detected):
        controller._on_tick()
    assert controller.status.state is TimerState.UNFINISHED
    assert tt.idle.pending() == []
    assert not controller.idle_detector.is_idle


def test_heartbeat_saves_last_input(controller, tt, source, clock, task):
    controller.start(task.id)
    clock.set(at(9, 30))
    source.set(300)
    controller.poll_idle()
    controller._save_heartbeat()
    assert tt.timer.status().last_seen_at == at(9, 25)


def test_restart_discards_unfinished_idle(qtbot, tt, source, clock, task, session_factory):
    tt.idle.went_idle(at(9, 10), task.id, IdleMode.ASK)
    TimerController(TimerService(session_factory, clock), clock, idle=tt.idle, idle_source=source)
    assert tt.idle.pending() == []


# --- диалоги ---


def review_buttons(page):
    from PySide6.QtWidgets import QPushButton

    return [
        b for b in page.findChildren(QPushButton) if b.text() == "Разобрать" and b.isVisibleTo(page)
    ]


def returned(controller, source, clock, task):
    controller.start(task.id)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    come_back(controller, source, clock, at(10, 28), at(10, 30))


def test_dialog_texts(qtbot, controller, actions, script, source, clock, task):
    returned(controller, source, clock, task)
    dialog = script.opened[0]
    assert isinstance(dialog, IdleDialog)
    assert dialog.title_label.text() == "Вас не было 23 минуты"
    assert dialog.subtitle_label.text() == "Таймер «Макет главной» продолжал идти. Чем это было?"
    assert dialog.work.caption.text() == "Учесть все 23 мин"
    assert [round(s, 3) for s in dialog.bar.shares()] == [round(65 / 90, 3), round(23 / 90, 3),
                                                          round(2 / 90, 3)]  # fmt: skip


def test_answer_work(qtbot, controller, actions, script, tt, source, clock, task, session_factory):
    script.on(IdleDialog, choose(Choice.WORK))
    with qtbot.waitSignal(actions.changed):
        returned(controller, source, clock, task)
    assert tt.idle.pending() == []
    assert all_entries(session_factory) == [(task.id, at(9), None)]


def test_answer_break(qtbot, controller, actions, script, tt, source, clock, task, session_factory):
    script.on(IdleDialog, choose(Choice.BREAK))
    returned(controller, source, clock, task)
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 5)),
        (task.id, at(10, 28), None),
    ]
    assert controller.status.started_at == at(10, 28)  # контроллер обновил статус


def test_answer_later_keeps_disputed(controller, actions, script, tt, source, clock, task):
    returned(controller, source, clock, task)  # диалог закрыт без ответа
    assert len(script.opened) == 1
    assert [i.ended_at for i in tt.idle.pending()] == [at(10, 28)]


def test_partial_dialog(qtbot, controller, actions, script, source, clock, task, session_factory):
    def partial(dialog):
        assert dialog.title_label.text() == "Сколько из 23 минут было работой?"
        assert dialog.subtitle_label.text() == "10:05–10:28 · Макет главной"
        dialog.time.set_value("10:20")
        dialog._on_time("10:20")
        assert dialog.work_label.label.text() == "Работа · 15 мин"
        assert dialog.break_label.label.text() == "Перерыв · 8 мин"
        return submit(dialog)

    script.on(IdleDialog, choose(Choice.PARTIAL))
    script.on(PartialDialog, partial)
    returned(controller, source, clock, task)
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 20)),
        (task.id, at(10, 28), None),
    ]


def test_partial_dialog_slider_and_errors(qtbot, tt, controller, actions, source, clock, task):
    returned(controller, source, clock, task)
    dialog = PartialDialog(None, tt.idle.pending()[0], UTC)
    qtbot.addWidget(dialog)
    dialog.slider.setValue(10 * 60)
    assert dialog.time.value() == "10:15"
    assert dialog.work_label.label.text() == "Работа · 10 мин"
    dialog.time.set_value("10:40")
    dialog.submit()
    assert dialog.split_at is None and dialog.time.help.text()
    dialog.time.set_value("10:15")
    dialog.submit()
    assert dialog.split_at == at(10, 15)


def test_partial_back_returns_to_question(controller, actions, script, tt, source, clock, task):
    script.on(IdleDialog, choose(Choice.PARTIAL), lambda d: Rejected)
    returned(controller, source, clock, task)
    assert [type(d) for d in script.opened] == [IdleDialog, PartialDialog, IdleDialog]
    assert len(tt.idle.pending()) == 1


def test_other_task_dialog(
    qtbot, controller, actions, script, source, clock, task, other_task, session_factory
):
    def other(dialog):
        assert dialog.title_label.text() == "Отнести 23 минуты к другой задаче"
        assert dialog.task.count() == 1  # текущая задача не предлагается
        dialog.task.set_task_id(other_task.id)
        dialog.amount.set_value("part")
        dialog.until.set_value("10:15")
        return submit(dialog)

    script.on(IdleDialog, choose(Choice.OTHER))
    script.on(OtherTaskDialog, other)
    returned(controller, source, clock, task)
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 5)),
        (other_task.id, at(10, 5), at(10, 15)),
        (task.id, at(10, 15), None),
    ]


def test_several_absences_in_one_question(
    qtbot, controller, actions, script, tt, source, clock, task, session_factory
):
    controller.start(task.id)
    # первое отсутствие — «Решить позже»
    go_away(controller, source, clock, at(9, 20), at(9, 30))
    come_back(controller, source, clock, at(9, 40), at(9, 40))
    assert len(tt.idle.pending()) == 1

    def answer_all(dialog):
        assert dialog.title_label.text() == "Пока вас не было — 2 отсутствия"
        assert [r.caption.text() for r in dialog.rows] == ["ещё не решено"] * 2
        dialog.rows[0].segments.buttons["work"].click()
        dialog.rows[1].segments.buttons["break"].click()
        assert dialog.rows[1].caption.text() == "Макет главной"
        return submit(dialog)

    script.on(MultiIdleDialog, answer_all)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    come_back(controller, source, clock, at(10, 28), at(10, 30))
    assert tt.idle.pending() == []
    assert all_entries(session_factory) == [
        (task.id, at(9), at(10, 5)),
        (task.id, at(10, 28), None),
    ]


def test_mark_all_break(controller, actions, script, tt, source, clock, task, session_factory):
    controller.start(task.id)
    go_away(controller, source, clock, at(9, 20), at(9, 30))
    come_back(controller, source, clock, at(9, 40), at(9, 40))

    def all_break(dialog):
        dialog.all_break.click()
        return submit(dialog)

    script.on(MultiIdleDialog, all_break)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    come_back(controller, source, clock, at(10, 28), at(10, 30))
    assert all_entries(session_factory) == [
        (task.id, at(9), at(9, 20)),
        (task.id, at(9, 40), at(10, 5)),
        (task.id, at(10, 28), None),
    ]


def test_new_return_while_dialog_open_reasks(
    qtbot, controller, actions, script, tt, source, clock, task
):
    """Вопрос открыт, а пользователь снова отошел и вернулся — один вопрос обо всем."""
    controller.start(task.id)
    calls = []

    def leave_again(dialog):
        calls.append(type(dialog))
        if len(calls) == 1:
            go_away(controller, source, clock, at(10, 5), at(10, 15))
            come_back(controller, source, clock, at(10, 28), at(10, 30))
            return dialog.result()
        return Rejected

    script.on(IdleDialog, leave_again)
    script.on(MultiIdleDialog, leave_again)
    go_away(controller, source, clock, at(9, 20), at(9, 30))
    come_back(controller, source, clock, at(9, 40), at(9, 40))
    assert calls == [IdleDialog, MultiIdleDialog]
    assert len(tt.idle.pending()) == 2


def test_locked_day_shows_error(qtbot, tt, controller, actions, script, task, clock):
    from app.timetracking.history import HistoryService

    controller.start(task.id)
    clock.set(at(10, 30))
    period_id = tt.idle.went_idle(at(10, 5), task.id, IdleMode.ASK)
    tt.idle.came_back(period_id, at(10, 28))
    controller.stop()
    clock.set(at(9, day=11))
    HistoryService(tt.idle._session_factory, clock, lambda: UTC).confirm_day(at(9).date())
    script.on(IdleDialog, choose(Choice.BREAK))
    with qtbot.waitSignal(controller.error):
        actions.ask()
    assert actions.last_error
    assert len(tt.idle.pending()) == 1


# --- «Сегодня» ---


def test_today_shows_disputed(qtbot, tt, controller, actions, script, source, clock, task):
    page = TodayPage(tt, controller, idle=actions)
    qtbot.addWidget(page)
    returned(controller, source, clock, task)  # «Решить позже»
    page.refresh()
    assert page.kpi_disputed.value.text() == "23 мин"
    assert page.kpi_tracked.value.text() == "1 ч 7 мин"
    assert page.decisions_count.label() == "1"
    assert any(s.is_disputed for s in page.timeline.segments())

    script.on(IdleDialog, choose(Choice.WORK))
    review = review_buttons(page)
    assert len(review) == 1
    review[0].click()
    assert page.kpi_disputed.value.text() == "—"
    assert page.kpi_tracked.value.text() == "1 ч 30 мин"


def test_today_shows_interval_while_away(qtbot, tt, controller, actions, source, clock, task):
    page = TodayPage(tt, controller, idle=actions)
    qtbot.addWidget(page)
    controller.start(task.id)
    go_away(controller, source, clock, at(10, 5), at(10, 15))
    page.refresh()
    assert page.kpi_disputed.value.text() == "10 мин"
    assert not review_buttons(page)


def test_resolve_records_resolution(controller, actions, script, tt, source, clock, task):
    script.on(IdleDialog, choose(Choice.BREAK))
    returned(controller, source, clock, task)
    from sqlalchemy import select

    from app.timetracking.models import IdlePeriod

    with tt.idle._session_factory() as session:
        stored = session.scalars(select(IdlePeriod)).one()
    assert stored.resolution is IdleResolution.BREAK
    assert stored.ended_at - stored.started_at == timedelta(minutes=23)


def test_main_window_wires_idle(qtbot, session_factory, clock, task):
    from app.core.main_window import MainWindow

    window = MainWindow(session_factory, clock)
    qtbot.addWidget(window)
    assert window.timer_controller.idle_service is window.timetracking.idle
    assert window.today._idle is window.idle_actions
    # с подменными часами реальный простой не читается
    window.timer_controller.start(task.id)
    assert window.timer_controller._idle_poll.isActive()
    window.timer_controller.poll_idle()
    assert window.timetracking.idle.pending() == []
