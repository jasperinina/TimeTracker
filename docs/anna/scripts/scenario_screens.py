"""Сквозной сценарий раздела «Фокус» для итогового отчета Григорьевой А.: одни данные
от создания профиля до повторного открытия истории. Снимки — реализованное приложение.

Сценарий (вт 10 ноября 2026, часы подменные, временная БД с миграциями):
1) 09:55 – создается профиль «Глубокая работа»: 50 мин, черный список сайтов
   youtube.com, vk.com, t.me и программы Telegram;
2) 10:00 – сводка перед запуском и запуск сессии;
3) 10:17 – активная сессия, затем досрочное завершение с подтверждением;
4) окно закрывается, приложение открывается заново над той же БД – вкладка «История».

Ограничения применяет блокировщик в памяти (системные hosts и процессы не меняются),
диалоги открываются через подменный exec, сервисы и интерфейс – настоящие.

Запуск: QT_QPA_PLATFORM=offscreen .venv/bin/python docs/anna/scripts/scenario_screens.py \
    [путь к Inter.ttf]
Результат: docs/anna/drafts/report/scn_*.png и scenario.json.
"""

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QFontDatabase, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from app.core.db import init_db  # noqa: E402
from app.core.main_window import MainWindow  # noqa: E402
from app.core.ui.theme import ThemeMode, theme  # noqa: E402
from app.focus.blocker.base import MemoryBlocker  # noqa: E402
from app.focus.domain.sessions import SessionService  # noqa: E402
from app.focus.startup import FocusStartup  # noqa: E402
from app.focus.ui.sessions import (  # noqa: E402
    SessionResultDialog,
    StartSessionDialog,
    StopSessionDialog,
)
from app.timetracking.clock import FakeClock  # noqa: E402

OUT = ROOT / "docs" / "anna" / "drafts" / "report"
TZ = datetime.now().astimezone().tzinfo
SIZE = (1280, 800)
TELEGRAM = r"C:\Users\user\AppData\Roaming\Telegram Desktop\Telegram.exe"
ACCEPTED = QDialog.DialogCode.Accepted


class ScreenBlocker(MemoryBlocker):
    """Правила только в памяти, но экраны выглядят как при обычном запуске."""

    simulated = False


def local(hour: int, minute: int) -> datetime:
    return datetime(2026, 11, 10, hour, minute, tzinfo=TZ)


def settle() -> None:
    for _ in range(6):
        QApplication.processEvents()


def compose(window, dialog) -> QPixmap:
    dialog.setGeometry(window.geometry())
    dialog.show()
    settle()
    base = window.grab()
    painter = QPainter(base)
    painter.drawPixmap(0, 0, dialog.grab())
    painter.end()
    return base


def save(pixmap: QPixmap, name: str) -> None:
    assert pixmap.save(str(OUT / name))
    print(OUT / name)


def make_window(factory, clock):
    sessions = SessionService(factory, ScreenBlocker(), clock.now)
    window = MainWindow(factory, clock, focus=FocusStartup(sessions))
    window.resize(*SIZE)
    window.sidebar.select("focus")
    window.show()
    settle()
    return window, sessions


def history(sessions) -> list[dict]:
    return [{"profile": s.profile_name, "start": s.started_at.astimezone(TZ).strftime("%H:%M"),
             "seconds": s.actual_seconds, "reason": s.end_reason.value}
            for s in sessions.history()]


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    if len(sys.argv) > 1:
        assert QFontDatabase.addApplicationFont(sys.argv[1]) >= 0, sys.argv[1]
    theme().install(app)
    theme().set_mode(ThemeMode.LIGHT)
    db = Path(tempfile.mkdtemp(prefix="focus-scenario-")) / "scenario.db"
    factory = init_db(db)
    clock = FakeClock(local(9, 55))
    window, sessions = make_window(factory, clock)
    section = window.focus_section
    log: dict = {}

    # 1. Новый профиль в редакторе
    section.create_profile()
    editor = section.editor
    editor.name.set_value("Глубокая работа")
    editor.duration.set_value("50")
    for site in ("https://www.youtube.com/feed", "vk.com", "t.me"):
        editor.site_input.set_value(site)
        assert editor.add_site(), site
    assert editor.add_app(TELEGRAM)
    settle()
    save(window.grab(), "scn_01_editor.png")
    editor.save()
    settle()
    profile = section._profiles.list()[0]
    log["profile"] = {"name": profile.name, "duration_min": profile.duration_min,
                      "rules": [r.value for r in profile.rules]}

    # 2–3. Запуск, активная сессия, досрочное завершение
    def script(dialog):
        if isinstance(dialog, StartSessionDialog):
            save(compose(window, dialog), "scn_02_start.png")
        elif isinstance(dialog, StopSessionDialog):
            save(compose(window, dialog), "scn_04_stop.png")
        elif isinstance(dialog, SessionResultDialog):
            save(compose(window, dialog), "scn_05_result.png")
        dialog.hide()
        return ACCEPTED

    section.open_dialog = script
    clock.set(local(10, 0))
    section.start_profile(profile.id)
    controller = section.session_controller
    controller.timer.stop()
    log["active_limits"] = {"sites": list(sessions._blocker.limits.sites),
                            "apps": list(sessions._blocker.limits.apps)}
    clock.set(local(10, 17))
    controller.refresh()
    settle()
    save(window.grab(), "scn_03_active.png")
    section.stop_session(controller.active.id)
    settle()
    log["after_stop"] = {"limits_cleared": sessions._blocker.limits is None,
                         "history": history(sessions)}

    # 4. Повторное открытие приложения над той же БД
    window.close()
    window.deleteLater()
    settle()
    clock.set(local(10, 25))
    reopened, sessions2 = make_window(init_db(db), clock)
    reopened.focus_section.tabs.setCurrentIndex(2)
    settle()
    save(reopened.grab(), "scn_06_history.png")
    log["reopened"] = history(sessions2)
    (OUT / "scenario.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    reopened.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
