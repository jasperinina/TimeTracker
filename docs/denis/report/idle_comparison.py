"""Сравнение способов учета для таблицы 17. Запуск из корня проекта:
python docs/denis/report/idle_comparison.py
"""

import gc
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from app.core.db import init_db  # noqa: E402
from app.timetracking.clock import FakeClock  # noqa: E402
from app.timetracking.idle import CameBack, IdleDetector, IdleMode, WentIdle  # noqa: E402
from app.timetracking.models import IdleResolution  # noqa: E402
from app.timetracking.module import TimeTracking  # noqa: E402
from app.timetracking.projects import ProjectDraft, TaskDraft  # noqa: E402

START = datetime(2026, 11, 10, 10, tzinfo=UTC)
AWAY = START.replace(hour=11, minute=5)
BACK = START.replace(hour=11, minute=28)
STOP = START.replace(hour=12, minute=30)


def measure(db: Path, answer: IdleResolution, mode: IdleMode | None, threshold: int = 0):
    sessions = init_db(db)
    try:
        clock = FakeClock(START)
        tt = TimeTracking(sessions, clock, tz=lambda: UTC)
        project = tt.projects.create(ProjectDraft(name="Редизайн сайта"))
        task = tt.tasks.create(project.id, TaskDraft(name="Макет главной"))
        tt.timer.start(task.id)
        if mode is not None:
            detector = IdleDetector(threshold * 60)
            clock.set(AWAY + timedelta(minutes=threshold))
            event = detector.observe(clock.now(), threshold * 60)
            assert isinstance(event, WentIdle) and event.since == AWAY
            period = tt.idle.went_idle(event.since, task.id, mode)
            if mode == IdleMode.AUTO_PAUSE:
                tt.timer.pause_idle(event.since)
            clock.set(BACK)
            returned = detector.observe(clock.now(), 0)
            assert isinstance(returned, CameBack)
            tt.idle.came_back(period, returned.back_at)
            if mode == IdleMode.AUTO_PAUSE:
                tt.timer.resume()
            else:
                split = AWAY.replace(minute=20) if answer == IdleResolution.PARTIAL else None
                tt.idle.resolve(period, answer, split_at=split)
        clock.set(STOP)
        tt.timer.stop()
        totals = tt.days.summary(START.date(), UTC)
        assert totals.disputed_seconds == 0
        return totals.tracked_seconds / 60
    finally:
        sessions.kw["bind"].dispose()


def main():
    rows = []
    with TemporaryDirectory() as folder:
        for answer, expected in (
            (IdleResolution.BREAK, 127),
            (IdleResolution.WORK, 150),
            (IdleResolution.PARTIAL, 142),
        ):
            for mode in (None, IdleMode.AUTO_PAUSE, IdleMode.ASK):
                for threshold in ((5, 10, 15) if mode else (0,)):
                    db = Path(folder) / f"case-{len(rows)}.db"
                    minutes = measure(db, answer, mode, threshold)
                    rows.append({
                        "scenario": answer.value,
                        "mode": mode.value if mode else "manual",
                        "threshold_min": threshold or None,
                        "reference_min": expected,
                        "tracked_min": minutes,
                        "error_min": minutes - expected,
                    })
        # Освобождаем соединения миграций до удаления файлов SQLite в Windows.
        gc.collect()
    result = {
        "session": "10:00–12:30",
        "no_input": "11:05–11:28",
        "partial_break": "11:20–11:28",
        "runs": rows,
    }
    Path(__file__).with_suffix(".json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
