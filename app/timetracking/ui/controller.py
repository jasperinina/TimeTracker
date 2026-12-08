"""Связь таймера с интерфейсом: единственная точка, через которую окно, трей и
горячие клавиши управляют таймером. Хранит последний снимок состояния, раз в
секунду сообщает о ходе времени и раз в 30 с сохраняет отметку активности (ФТ-5).

Бездействие (ФТ-8): пока идет учет, раз в секунду опрашивается источник простоя.
Простой дольше порога — интервал становится спорным (режим «спрашивать») или таймер
встает на автопаузу. Когда пользователь вернулся, контроллер сообщает об этом
сигналом idle_returned (нужен вопрос «Вас не было N минут») или idle_auto_paused
(уведомление «Учёт на паузе»). Отметка активности — время последнего ввода, поэтому
после сбоя конец сессии предлагается по реальной активности.
"""

import logging
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

from app.timetracking.clock import Clock
from app.timetracking.errors import TimeTrackingError
from app.timetracking.idle import (
    CameBack,
    IdleDetector,
    IdleMode,
    IdleService,
    IdleSettings,
    IdleSource,
    WentIdle,
)
from app.timetracking.timer import HEARTBEAT_INTERVAL_S, TimerService, TimerState, TimerStatus

log = logging.getLogger(__name__)

# Секундный тик, пришедший позже этого срока, означает сон компьютера или зависание:
# конец сессии надо уточнить у пользователя (П2 · 08)
SLEEP_GAP_S = 120
# Опрос простоя: задержка обнаружения после порога — не больше интервала опроса
IDLE_POLL_MS = 1000


class TimerController(QObject):
    status_changed = Signal(object)  # TimerStatus
    tick = Signal()  # раз в секунду, пока идет учет
    error = Signal(str)  # текст ошибки для пользователя
    unfinished_detected = Signal()  # после сна осталась открытая запись
    idle_started = Signal(object)  # WentIdle — простой превысил порог
    idle_returned = Signal(object)  # IdleInfo — вернулись, нужен ответ (режим «спрашивать»)
    idle_auto_paused = Signal(object)  # CameBack — вернулись после автопаузы

    def __init__(
        self,
        timer: TimerService,
        clock: Clock,
        parent: QObject | None = None,
        idle: IdleService | None = None,
        idle_source: IdleSource | None = None,
    ):
        super().__init__(parent)
        self._timer = timer
        self._clock = clock
        self._status = timer.status()
        self._paused_elapsed = 0.0

        self._idle = idle if idle_source is not None else None
        self._idle_source = idle_source
        self.idle_settings = IdleSettings()
        self.idle_detector = IdleDetector(self.idle_settings.threshold_s)
        self._idle_period_id: int | None = None
        self._idle_mode = IdleMode.ASK
        self._last_idle_s: float | None = None
        self._idle_poll = QTimer(self)
        self._idle_poll.setInterval(IDLE_POLL_MS)
        self._idle_poll.timeout.connect(self.poll_idle)
        if self._idle is not None:
            try:
                self._idle.discard_unfinished()
                self.idle_settings = self._idle.settings()
            except Exception:  # без бездействия учет все равно должен работать
                log.exception("Не удалось подготовить определение бездействия")

        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self._on_tick)
        self._last_tick = clock.now()
        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(HEARTBEAT_INTERVAL_S * 1000)
        self._heartbeat.timeout.connect(self._save_heartbeat)
        self._sync_timers()

    @property
    def status(self) -> TimerStatus:
        return self._status

    def now(self) -> datetime:
        return self._clock.now()

    def elapsed_seconds(self) -> float:
        """Время текущего отрезка. На паузе показывается отрезок до паузы
        (продуктовое предположение: так видно, сколько длился последний заход)."""
        if self._status.state is TimerState.PAUSED:
            return self._paused_elapsed
        return self._status.elapsed_seconds(self._clock.now())

    # --- действия ---

    def start(self, task_id: int, started_at: datetime | None = None) -> bool:
        return self._run(lambda: self._timer.start(task_id, started_at))

    def pause(self) -> bool:
        return self._run(self._timer.pause)

    def resume(self) -> bool:
        return self._run(self._timer.resume)

    def stop(self) -> bool:
        return self._run(self._timer.stop)

    def toggle_pause(self) -> bool:
        if self._status.state is TimerState.RUNNING:
            return self.pause()
        if self._status.state is TimerState.PAUSED:
            return self.resume()
        return False

    def resolve_unfinished(self, ended_at: datetime) -> bool:
        return self._run(lambda: self._timer.resolve_unfinished(ended_at))

    def refresh(self) -> None:
        self._set_status(self._timer.status())

    def reload_idle_settings(self) -> None:
        if self._idle is not None:
            self.idle_settings = self._idle.settings()
            self.idle_detector.threshold_s = self.idle_settings.threshold_s

    @property
    def idle_service(self) -> IdleService | None:
        return self._idle

    def last_input_at(self) -> datetime | None:
        """Время последнего ввода по последнему опросу (None — неизвестно)."""
        if self._last_idle_s is None:
            return None
        return self._clock.now() - timedelta(seconds=round(self._last_idle_s))

    # --- бездействие ---

    def poll_idle(self) -> None:
        if self._idle is None:
            return
        now = self._clock.now()
        try:
            seconds = self._idle_source.idle_seconds()
        except Exception:  # noqa: BLE001  сбой системного вызова не должен ронять учет
            log.exception("Не удалось узнать время простоя")
            seconds = None
        self._last_idle_s = seconds
        event = self.idle_detector.observe(now, seconds)
        try:
            if isinstance(event, WentIdle):
                self._went_idle(event)
            elif isinstance(event, CameBack):
                self._came_back(event)
        except TimeTrackingError as exc:
            self.error.emit(str(exc))
        except Exception:
            log.exception("Ошибка обработки бездействия")
        self._sync_timers()

    def _went_idle(self, event: WentIdle) -> None:
        if self._status.state is not TimerState.RUNNING:
            self.idle_detector.reset()
            return
        self._idle_mode = self.idle_settings.mode
        self._idle_period_id = self._idle.went_idle(
            event.since, self._status.task_id, self._idle_mode
        )
        if self._idle_mode is IdleMode.AUTO_PAUSE:
            self._run(lambda: self._timer.pause_idle(event.since))
        self.idle_started.emit(event)

    def _came_back(self, event: CameBack) -> None:
        period_id, self._idle_period_id = self._idle_period_id, None
        if period_id is None:
            return
        info = self._idle.came_back(period_id, event.back_at)
        if self._idle_mode is IdleMode.AUTO_PAUSE:
            if self._status.state is TimerState.PAUSED:
                self.idle_auto_paused.emit(event)
        else:
            self.idle_returned.emit(info)

    def _idle_waiting(self) -> bool:
        """После автопаузы опрос продолжается до возвращения пользователя."""
        return self.idle_detector.is_idle and self._idle_period_id is not None

    # --- внутреннее ---

    def _on_tick(self) -> None:
        now = self._clock.now()
        slept = (now - self._last_tick).total_seconds() > SLEEP_GAP_S
        self._last_tick = now
        if slept and self._status.state is TimerState.RUNNING:
            self._set_status(self._timer.mark_unfinished())
            self.unfinished_detected.emit()
            return
        self.tick.emit()

    def _run(self, action) -> bool:
        try:
            status = action()
        except TimeTrackingError as exc:
            self.error.emit(str(exc))
            self.refresh()
            return False
        self._set_status(status)
        return True

    def _set_status(self, status: TimerStatus) -> None:
        self._idle_on_status(status)
        if status.state is TimerState.PAUSED:
            if self._status.state is TimerState.RUNNING:
                self._paused_elapsed = self._status.elapsed_seconds(self._clock.now())
        else:
            self._paused_elapsed = 0.0
        self._status = status
        self._sync_timers()
        self.status_changed.emit(status)

    def _idle_on_status(self, status: TimerStatus) -> None:
        """Пользователь сам изменил таймер во время простоя — значит, он вернулся."""
        if self._idle is None or not self.idle_detector.is_idle:
            return
        if status.state is TimerState.RUNNING and self._status.state is TimerState.RUNNING:
            return
        if status.state is TimerState.UNFINISHED:
            # компьютер уснул: конец сессии уточняет диалог незавершенной сессии
            if self._idle_period_id is not None and self._idle_mode is IdleMode.ASK:
                self._idle.discard(self._idle_period_id)
            self._idle_period_id = None
            self.idle_detector.reset()
            return
        if self._idle_mode is IdleMode.AUTO_PAUSE and status.state is TimerState.PAUSED:
            return  # это сама автопауза: ждем возвращения
        event = self.idle_detector.came_back_now(self._clock.now())
        period_id, self._idle_period_id = self._idle_period_id, None
        if period_id is None or event is None:
            return
        try:
            info = self._idle.came_back(period_id, event.back_at)
        except Exception:
            log.exception("Не удалось закрыть интервал бездействия")
            return
        if self._idle_mode is IdleMode.ASK:
            # вопрос задается после смены состояния, чтобы окно видело новый статус
            QTimer.singleShot(0, lambda: self.idle_returned.emit(info))

    def _sync_timers(self) -> None:
        running = self._status.state is TimerState.RUNNING
        for qtimer in (self._ticker, self._heartbeat):
            if running and not qtimer.isActive():
                self._last_tick = self._clock.now()
                qtimer.start()
            elif not running:
                qtimer.stop()
        poll = self._idle is not None and (running or self._idle_waiting())
        if poll and not self._idle_poll.isActive():
            if running and not self.idle_detector.is_idle:
                self.reload_idle_settings()
            self._idle_poll.start()
        elif not poll:
            self._idle_poll.stop()
            if not self._idle_waiting():
                self.idle_detector.reset()

    def _save_heartbeat(self) -> None:
        try:
            self._timer.heartbeat(self.last_input_at())
        except Exception:  # сбой записи отметки не должен останавливать учет
            log.exception("Не удалось сохранить отметку активности")
