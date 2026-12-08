"""Сводка дня для раздела «Сегодня» и трея (П2 · 09): учтено, оценки, спорное,
пропуски, итоги по проектам и задачам, отрезки для шкалы дня.

Спорное — части записей, попавшие в интервал бездействия без ответа (ФТ-9).
Оно не входит в «Учтено» и в итоги по проектам, пока пользователь не ответит.

День — календарные сутки в часовом поясе пользователя; границы переводятся в UTC.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, tzinfo

from sqlalchemy.orm import sessionmaker

from app.timetracking.clock import Clock
from app.timetracking.entries import EntryService
from app.timetracking.idle import IdleInfo, IdleService
from app.timetracking.intervals import Period, day_period

# Продуктовое предположение: перерыв между записями от 10 минут считается пропуском,
# более короткие паузы — обычные переходы между задачами
GAP_MIN_SECONDS = 10 * 60


@dataclass(frozen=True)
class Segment:
    """Отрезок шкалы дня, уже обрезанный по границам дня."""

    entry_id: int | None  # None — пропуск
    started_at: datetime
    ended_at: datetime
    task_id: int | None = None
    task_name: str = ""
    project_id: int | None = None
    project_name: str = ""
    color: str = ""
    is_estimate: bool = False
    is_running: bool = False
    idle_id: int | None = None  # спорная часть записи: номер интервала бездействия

    @property
    def seconds(self) -> float:
        return (self.ended_at - self.started_at).total_seconds()

    @property
    def is_gap(self) -> bool:
        return self.entry_id is None

    @property
    def is_disputed(self) -> bool:
        return self.idle_id is not None


@dataclass(frozen=True)
class ProjectDayTotal:
    project_id: int
    name: str
    color: str
    seconds: float
    task_names: list[str]


@dataclass(frozen=True)
class DaySummary:
    day: date
    period: Period
    segments: list[Segment] = field(default_factory=list)  # учтенные части записей
    gaps: list[Segment] = field(default_factory=list)
    disputed: list[Segment] = field(default_factory=list)  # спорные части записей
    idle: list[IdleInfo] = field(default_factory=list)  # спорные интервалы дня
    projects: list[ProjectDayTotal] = field(default_factory=list)
    task_seconds: dict[int, float] = field(default_factory=dict)

    @property
    def tracked_seconds(self) -> float:
        return sum(s.seconds for s in self.segments)

    @property
    def estimate_seconds(self) -> float:
        return sum(s.seconds for s in self.segments if s.is_estimate)

    @property
    def disputed_seconds(self) -> float:
        return sum(s.seconds for s in self.disputed)

    @property
    def gap_seconds(self) -> float:
        return sum(g.seconds for g in self.gaps)

    @property
    def first_start(self) -> datetime | None:
        return min((s.started_at for s in self.segments + self.disputed), default=None)

    @property
    def last_end(self) -> datetime | None:
        return max((s.ended_at for s in self.segments + self.disputed), default=None)


class DayService:
    def __init__(self, session_factory: sessionmaker, clock: Clock) -> None:
        self._entries = EntryService(session_factory, clock)
        self._idle = IdleService(session_factory, clock)
        self._clock = clock

    def summary(self, day: date, tz: tzinfo) -> DaySummary:
        period = day_period(day, tz)
        now = self._clock.now()
        segments = []
        for entry in self._entries.in_period(period):
            start = max(entry.started_at, period.start)
            end = min(entry.ended_at or now, period.end)
            if end <= start:
                continue
            project = entry.task.project
            segments.append(
                Segment(
                    entry_id=entry.id,
                    started_at=start,
                    ended_at=end,
                    task_id=entry.task_id,
                    task_name=entry.task.name,
                    project_id=project.id,
                    project_name=project.name,
                    color=project.color,
                    is_estimate=entry.is_estimate,
                    is_running=entry.ended_at is None,
                )
            )
        idle = self._idle.pending(period)
        segments, disputed = split_disputed(segments, idle, now)
        return DaySummary(
            day=day,
            period=period,
            segments=segments,
            gaps=find_gaps(segments + disputed),
            disputed=disputed,
            idle=idle,
            projects=project_totals(segments),
            task_seconds=task_totals(segments),
        )


def split_disputed(
    segments: list[Segment], idle: list[IdleInfo], now: datetime
) -> tuple[list[Segment], list[Segment]]:
    """Делит отрезки записей на учтенные и спорные (попавшие в интервалы без ответа)."""
    kept: list[Segment] = []
    disputed: list[Segment] = []
    for segment in segments:
        pieces = [segment]
        for period in idle:
            start, end = period.started_at, period.end_or(now)
            rest = []
            for piece in pieces:
                x, y = max(start, piece.started_at), min(end, piece.ended_at)
                if x >= y:
                    rest.append(piece)
                    continue
                if piece.started_at < x:
                    rest.append(replace(piece, ended_at=x, is_running=False))
                running = piece.is_running and y == piece.ended_at
                disputed.append(
                    replace(piece, started_at=x, ended_at=y, idle_id=period.id, is_running=running)
                )
                if y < piece.ended_at:
                    rest.append(replace(piece, started_at=y))
            pieces = rest
        kept.extend(pieces)
    kept.sort(key=lambda s: s.started_at)
    disputed.sort(key=lambda s: s.started_at)
    return kept, disputed


def find_gaps(segments: list[Segment], min_seconds: float = GAP_MIN_SECONDS) -> list[Segment]:
    """Пропуски между записями дня — только внутри рабочего промежутка
    (от первой записи до последней), до первой и после последней не считаются."""
    gaps = []
    covered_until: datetime | None = None
    for segment in sorted(segments, key=lambda s: s.started_at):
        if covered_until is not None:
            pause = (segment.started_at - covered_until).total_seconds()
            if pause >= min_seconds:
                gaps.append(Segment(None, covered_until, segment.started_at))
        covered_until = max(covered_until or segment.ended_at, segment.ended_at)
    return gaps


def project_totals(segments: list[Segment]) -> list[ProjectDayTotal]:
    """Итоги по проектам: от большего к меньшему, задачи — в порядке первой работы."""
    seconds: dict[int, float] = defaultdict(float)
    tasks: dict[int, list[str]] = defaultdict(list)
    info: dict[int, tuple[str, str]] = {}
    for s in segments:
        seconds[s.project_id] += s.seconds
        info[s.project_id] = (s.project_name, s.color)
        if s.task_name not in tasks[s.project_id]:
            tasks[s.project_id].append(s.task_name)
    totals = [
        ProjectDayTotal(pid, info[pid][0], info[pid][1], secs, tasks[pid])
        for pid, secs in seconds.items()
    ]
    return sorted(totals, key=lambda t: t.seconds, reverse=True)


def task_totals(segments: list[Segment]) -> dict[int, float]:
    result: dict[int, float] = defaultdict(float)
    for s in segments:
        result[s.task_id] += s.seconds
    return dict(result)
