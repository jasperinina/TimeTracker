"""Бездействие: определение простоя и ответы на вопрос «Вас не было N минут»
(ФТ-8, ФТ-9, гипотеза H02, отчет — раздел 5.3, рисунок 5).

Пока идет таймер, интерфейс раз в секунду спрашивает у источника простоя, сколько
секунд не было ввода с клавиатуры и мыши. Когда простой дольше порога:
- режим «спрашивать» (по умолчанию) — интервал становится спорным (IdlePeriod без
  ответа), записи учета не меняются; когда пользователь вернулся, его спрашивают,
  чем это было;
- режим «автопауза» — таймер встает на паузу в момент последнего ввода.

Ответы (resolve) меняют записи учета в одной транзакции: «Перерыв» вырезает интервал
из записей, «Частично» — его конец, «Другая задача» переносит интервал на другую
задачу. Итог дня при этом пересчитывается по записям. Подтвержденные дни не меняются.

Источник простоя подменяется так же, как часы: в тестах FakeIdleSource.
"""

import ctypes
import logging
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.events import TimerEvents
from app.core.models import AppSetting, Task
from app.timetracking.clock import Clock
from app.timetracking.entries import ensure_unlocked, get_task
from app.timetracking.errors import NotFoundError, TimerStateError, ValidationError
from app.timetracking.intervals import Period, TzProvider
from app.timetracking.models import IdlePeriod, IdleResolution, TimeEntry

log = logging.getLogger(__name__)

# --- источник простоя ---


class IdleSource(Protocol):
    def idle_seconds(self) -> float | None:
        """Сколько секунд не было ввода; None — система не сообщает."""
        ...


class NullIdleSource:
    """Простой неизвестен: бездействие не определяется."""

    def idle_seconds(self) -> float | None:
        return None


class FakeIdleSource:
    """Управляемый простой для тестов и предпросмотра."""

    def __init__(self, seconds: float | None = 0.0) -> None:
        self.seconds = seconds

    def idle_seconds(self) -> float | None:
        return self.seconds

    def set(self, seconds: float | None) -> None:
        self.seconds = seconds


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


class WindowsIdleSource:
    """Windows: GetLastInputInfo — время последнего ввода в текущем сеансе в отсчетах
    GetTickCount (мс с запуска системы, 32 бита — переполнение через 49,7 сут
    учитывается вычитанием по модулю 2³²). Вызов не требует прав администратора
    и стоит микросекунды, поэтому опрос раз в секунду не нагружает процессор (НФТ-5).
    https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo
    """

    def __init__(self) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32")
        self._user32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LastInputInfo)]
        self._user32.GetLastInputInfo.restype = ctypes.c_int
        self._kernel32.GetTickCount.restype = ctypes.c_uint

    def idle_seconds(self) -> float | None:
        info = _LastInputInfo()
        info.cbSize = ctypes.sizeof(_LastInputInfo)
        if not self._user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        tick = self._kernel32.GetTickCount()
        return ((tick - info.dwTime) & 0xFFFFFFFF) / 1000


class MacIdleSource:
    """macOS: HIDIdleTime (нс) из ioreg. Заготовка — на macOS не проверялась;
    при ошибке возвращает None, и бездействие не определяется."""

    _pattern = re.compile(r'"HIDIdleTime"\s*=\s*(\d+)')

    def idle_seconds(self) -> float | None:
        try:
            output = subprocess.run(
                ["ioreg", "-c", "IOHIDSystem", "-d", "4"],
                capture_output=True,
                text=True,
                timeout=2,
                check=True,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        match = self._pattern.search(output)
        return int(match.group(1)) / 1e9 if match else None


def system_idle_source() -> IdleSource:
    try:
        if sys.platform == "win32":
            return WindowsIdleSource()
        if sys.platform == "darwin":
            return MacIdleSource()
    except OSError:
        log.exception("Источник простоя недоступен")
    return NullIdleSource()


# --- настройки ---


class IdleMode(StrEnum):
    ASK = "ask"  # «Спрашивать» — по умолчанию (H02, П1 · 04)
    AUTO_PAUSE = "auto_pause"  # «Автопауза»


# Продуктовое предположение (отчет, 5.3): порог 10 мин, уточняется при проверке H02
DEFAULT_THRESHOLD_S = 10 * 60
MIN_THRESHOLD_S = 30  # меньше — только для проверок
MAX_THRESHOLD_S = 4 * 3600
THRESHOLD_KEY = "tt.idle.threshold_s"
MODE_KEY = "tt.idle.mode"


@dataclass(frozen=True)
class IdleSettings:
    threshold_s: int = DEFAULT_THRESHOLD_S
    mode: IdleMode = IdleMode.ASK

    def __post_init__(self) -> None:
        if not MIN_THRESHOLD_S <= self.threshold_s <= MAX_THRESHOLD_S:
            raise ValidationError("Порог бездействия — от 30 секунд до 4 часов", field="threshold")


# --- определение простоя (без Qt и БД) ---


@dataclass(frozen=True)
class WentIdle:
    """Простой превысил порог. since — момент последнего ввода."""

    since: datetime
    detected_at: datetime


@dataclass(frozen=True)
class CameBack:
    """После простоя снова был ввод: интервал [since, back_at)."""

    since: datetime
    back_at: datetime

    @property
    def seconds(self) -> float:
        return (self.back_at - self.since).total_seconds()


# Время последнего ввода вычисляется как «сейчас минус простой», а «сейчас» в часах
# учета без долей секунды, поэтому соседние опросы расходятся до секунды
JITTER_S = 2


class IdleDetector:
    """Автомат «активен ⇄ отошел» по последовательности опросов источника."""

    def __init__(self, threshold_s: float) -> None:
        self.threshold_s = threshold_s
        self.since: datetime | None = None

    @property
    def is_idle(self) -> bool:
        return self.since is not None

    def observe(self, now: datetime, idle_seconds: float | None) -> WentIdle | CameBack | None:
        if idle_seconds is None:
            return None
        last_input = now - timedelta(seconds=round(idle_seconds))
        if self.since is None:
            if idle_seconds >= self.threshold_s:
                self.since = last_input
                return WentIdle(last_input, now)
            return None
        if (last_input - self.since).total_seconds() > JITTER_S:
            event = CameBack(self.since, max(last_input, self.since + timedelta(seconds=1)))
            self.since = None
            return event
        return None

    def came_back_now(self, now: datetime) -> CameBack | None:
        """Ввод был только что (пользователь нажал кнопку в окне), а опрос еще не прошел."""
        if self.since is None:
            return None
        event = CameBack(self.since, max(now, self.since + timedelta(seconds=1)))
        self.since = None
        return event

    def reset(self) -> None:
        self.since = None


# --- решения ---


@dataclass(frozen=True)
class IdleInfo:
    """Спорный интервал для интерфейса."""

    id: int
    started_at: datetime
    ended_at: datetime | None  # None — пользователь еще не вернулся
    task_id: int | None
    task_name: str
    project_name: str
    project_color: str

    def end_or(self, now: datetime) -> datetime:
        return self.ended_at or now

    def seconds(self, now: datetime) -> float:
        return (self.end_or(now) - self.started_at).total_seconds()


class IdleService:
    def __init__(
        self,
        session_factory: sessionmaker,
        clock: Clock,
        events: TimerEvents | None = None,
        tz: TzProvider = lambda: None,
        on_entries_changed=None,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._events = events
        self._tz = tz
        # таймер перечитывает открытую запись: ответ мог ее разделить
        self._on_entries_changed = on_entries_changed

    # --- настройки ---

    def settings(self) -> IdleSettings:
        with self._session_factory() as session:
            threshold = session.get(AppSetting, THRESHOLD_KEY)
            mode = session.get(AppSetting, MODE_KEY)
        try:
            return IdleSettings(
                int(threshold.value) if threshold else DEFAULT_THRESHOLD_S,
                IdleMode(mode.value) if mode else IdleMode.ASK,
            )
        except (ValueError, ValidationError):
            log.warning("Неверные настройки бездействия — используются значения по умолчанию")
            return IdleSettings()

    def save_settings(self, settings: IdleSettings) -> None:
        with self._session_factory.begin() as session:
            session.merge(AppSetting(key=THRESHOLD_KEY, value=str(settings.threshold_s)))
            session.merge(AppSetting(key=MODE_KEY, value=settings.mode.value))

    # --- ход бездействия ---

    def went_idle(self, since: datetime, task_id: int | None, mode: IdleMode) -> int:
        """Простой превысил порог: интервал становится спорным (режим «спрашивать»)
        или сразу помечается автопаузой. Возвращает номер интервала."""
        now = self._clock.now()
        with self._session_factory.begin() as session:
            period = IdlePeriod(
                started_at=min(since, now),
                task_id=task_id,
                resolution=IdleResolution.AUTO_PAUSE if mode is IdleMode.AUTO_PAUSE else None,
                resolved_at=now if mode is IdleMode.AUTO_PAUSE else None,
            )
            session.add(period)
            session.flush()
            period_id = period.id
        if self._events is not None:
            self._events.idle_detected.emit(int((now - since).total_seconds()))
        return period_id

    def came_back(self, period_id: int, back_at: datetime) -> IdleInfo:
        with self._session_factory.begin() as session:
            period = self._get(session, period_id)
            period.ended_at = max(min(back_at, self._clock.now()),
                                  period.started_at + timedelta(seconds=1))  # fmt: skip
            session.flush()
            return self._info(session, period)

    def discard(self, period_id: int) -> None:
        """Интервал больше не нужен: компьютер уснул (конец сессии уточняется отдельно)."""
        with self._session_factory.begin() as session:
            period = session.get(IdlePeriod, period_id)
            if period is not None:
                session.delete(period)

    def discard_unfinished(self) -> int:
        """При запуске: интервалы без конца остались от прошлого запуска. Конец сессии
        уточняется диалогом незавершенной сессии по времени последнего ввода,
        поэтому такие интервалы удаляются (продуктовое предположение)."""
        with self._session_factory.begin() as session:
            periods = list(session.scalars(select(IdlePeriod).where(IdlePeriod.ended_at.is_(None))))
            for period in periods:
                session.delete(period)
            return len(periods)

    # --- чтение ---

    def pending(self, period: Period | None = None) -> list[IdleInfo]:
        """Спорные интервалы (без ответа) по времени начала; period — только задевающие его."""
        with self._session_factory() as session:
            query = (
                select(IdlePeriod)
                .where(IdlePeriod.resolution.is_(None))
                .order_by(IdlePeriod.started_at)
            )
            if period is not None:
                query = query.where(
                    IdlePeriod.started_at < period.end,
                    or_(IdlePeriod.ended_at.is_(None), IdlePeriod.ended_at > period.start),
                )
            return [self._info(session, p) for p in session.scalars(query)]

    def get(self, period_id: int) -> IdlePeriod:
        with self._session_factory() as session:
            return self._get(session, period_id)

    # --- ответы (ФТ-9) ---

    def resolve(
        self,
        period_id: int,
        resolution: IdleResolution,
        split_at: datetime | None = None,
        target_task_id: int | None = None,
    ) -> None:
        """Применяет ответ. PARTIAL: работа до split_at, остаток — перерыв.
        OTHER_TASK: интервал до split_at (по умолчанию весь) — к target_task_id."""
        now = self._clock.now()
        with self._session_factory.begin() as session:
            period = self._get(session, period_id)
            if not period.is_pending:
                raise TimerStateError("На этот интервал уже ответили")
            if period.ended_at is None:
                raise TimerStateError("Вы ещё не вернулись — ответить можно после возврата")
            start, end = period.started_at, period.ended_at
            if resolution is IdleResolution.PARTIAL:
                cut = self._inside(split_at, start, end)
                self._carve(session, cut, end, now, None)
            elif resolution is IdleResolution.BREAK:
                self._carve(session, start, end, now, None)
            elif resolution is IdleResolution.OTHER_TASK:
                if target_task_id is None:
                    raise ValidationError("Выберите задачу", field="task")
                get_task(session, target_task_id)
                until = end if split_at is None else self._inside(split_at, start, end)
                self._carve(session, start, until, now, target_task_id)
            elif resolution is not IdleResolution.WORK:
                raise ValueError(f"Недопустимый ответ: {resolution}")
            period.resolution = resolution
            period.split_at = split_at if resolution in (
                IdleResolution.PARTIAL, IdleResolution.OTHER_TASK) else None  # fmt: skip
            period.target_task_id = target_task_id
            period.resolved_at = now
        if self._on_entries_changed is not None and resolution is not IdleResolution.WORK:
            self._on_entries_changed()

    # --- внутреннее ---

    @staticmethod
    def _inside(moment: datetime | None, start: datetime, end: datetime) -> datetime:
        if moment is None or not start < moment < end:
            raise ValidationError("Время должно быть внутри интервала", field="split_at")
        return moment

    def _carve(
        self, session: Session, a: datetime, b: datetime, now: datetime, task_id: int | None
    ) -> None:
        """Вырезает [a, b) из записей учета; task_id — перенести вырезанное на задачу.
        Открытая запись продолжается после b (учет не прерывается)."""
        ensure_unlocked(session, a, b, self._tz())
        entries = list(
            session.scalars(
                select(TimeEntry)
                .where(
                    TimeEntry.started_at < b,
                    or_(TimeEntry.ended_at.is_(None), TimeEntry.ended_at > a),
                )
                .order_by(TimeEntry.started_at)
            )
        )
        moved: list[TimeEntry] = []
        for entry in entries:
            is_open = entry.ended_at is None
            s, e = entry.started_at, entry.ended_at or now
            x, y = max(a, s), min(b, e)
            if x >= y:
                continue
            if task_id is not None:
                moved.append(
                    TimeEntry(
                        task_id=task_id,
                        started_at=x,
                        ended_at=y,
                        last_seen_at=y,
                        source=entry.source,
                        is_estimate=entry.is_estimate,
                    )
                )
            if is_open:
                if s < x:
                    # открытая запись делится: начало закрывается, продолжение — новая
                    # открытая запись (сначала закрыть: открыта может быть только одна)
                    last_seen = entry.last_seen_at
                    entry.ended_at = x
                    entry.last_seen_at = min(last_seen, x)
                    session.flush()
                    session.add(
                        TimeEntry(
                            task_id=entry.task_id,
                            started_at=y,
                            last_seen_at=max(last_seen, y),
                            source=entry.source,
                            is_estimate=entry.is_estimate,
                            note=entry.note,
                        )
                    )
                else:
                    entry.started_at = y
                    entry.last_seen_at = max(entry.last_seen_at, y)
            elif s < x and y < e:
                entry.ended_at = x
                session.add(
                    TimeEntry(
                        task_id=entry.task_id,
                        started_at=y,
                        ended_at=e,
                        last_seen_at=max(entry.last_seen_at, y),
                        source=entry.source,
                        is_estimate=entry.is_estimate,
                        note=entry.note,
                        reviewed_at=entry.reviewed_at,
                    )
                )
                entry.last_seen_at = min(entry.last_seen_at, x)
            elif s < x:
                entry.ended_at = x
                entry.last_seen_at = min(entry.last_seen_at, x)
            elif y < e:
                entry.started_at = y
                entry.last_seen_at = max(entry.last_seen_at, y)
            else:
                session.delete(entry)
            session.flush()
        for entry in moved:
            session.add(entry)
        session.flush()

    @staticmethod
    def _get(session: Session, period_id: int) -> IdlePeriod:
        period = session.get(IdlePeriod, period_id)
        if period is None:
            raise NotFoundError("Интервал бездействия не найден")
        return period

    @staticmethod
    def _info(session: Session, period: IdlePeriod) -> IdleInfo:
        task = session.get(Task, period.task_id) if period.task_id is not None else None
        return IdleInfo(
            id=period.id,
            started_at=period.started_at,
            ended_at=period.ended_at,
            task_id=period.task_id,
            task_name=task.name if task else "Задача удалена",
            project_name=task.project.name if task else "",
            project_color=task.project.color if task else "indigo",
        )
