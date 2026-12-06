"""Живая проверка расширений; своя БД/hosts, программы не ограничиваются.

run держит мягкую сессию до stop/crash, максимум 240 секунд. Управление —
отдельные вызовы этого же скрипта. Проверки страниц выполняются через UI браузера.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from app.core.db import init_db
from app.focus.blocker.browser import BrowserBlocker
from app.focus.blocker.hosts import HostsBlocker
from app.focus.blocker.windows import WindowsBlocker
from app.focus.browser.state import read_json, write_json
from app.focus.domain.models import ListMode
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.domain.sessions import SessionService

OUT = Path(__file__).resolve().parents[2] / "drafts/qa/live-sites"


def report(state, **values):
    value = {"state": state, "time": time.time(), **values}
    write_json(OUT / "status.json", value)
    print(json.dumps(value, ensure_ascii=True), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "stop", "crash", "recover", "status"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    command = OUT / "command.json"
    browser = BrowserBlocker()
    if args.action == "status":
        print(json.dumps({"status": read_json(OUT / "status.json"),
                          "clients": browser._clients(),
                          "policy": read_json(browser.directory / "policy.json")},
                         ensure_ascii=True), flush=True)
        return
    if args.action in ("stop", "crash"):
        write_json(command, {"action": args.action})
        return
    hosts = OUT / "temporary-hosts"
    if not hosts.exists():
        hosts.write_bytes(b"# Isolated live extension QA\r\n")
    baseline = hosts.read_bytes()
    blocker = WindowsBlocker(hosts=HostsBlocker(hosts, flush=lambda: None), browser=browser)
    factory = init_db(OUT / "sessions.db")
    sessions = SessionService(factory, blocker)
    if args.action == "recover":
        result = sessions.recover()
        assert sessions.active() is None
        assert hosts.read_bytes() == baseline
        report("recovered", reason=result.end_reason.value if result else None,
               clients=browser._clients())
        factory.kw["bind"].dispose()
        return
    command.unlink(missing_ok=True)
    session = None
    try:
        assert sessions.active() is None, "Recover previous QA session first"
        profiles = ProfileService(factory)
        profile = profiles.create(ProfileDraft(f"Проверка расширений {time.time_ns()}", 5,
                                              sites=("example.com",),
                                              site_mode=ListMode.WHITE))
        session = sessions.start(sessions.preview(profile.id))
        assert hosts.read_bytes() == baseline
        report("active", session_id=session.id, clients=browser._clients())
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            action = read_json(command).get("action")
            if action == "crash":
                report("crashed", session_id=session.id)
                os._exit(23)  # Преднамеренно без finally; проверяется истечение lease.
            if action == "stop":
                break
            sessions.tick()
            time.sleep(0.5)
    finally:
        if session is not None and sessions.active() is not None:
            result = sessions.stop(session.id)
            report("stopped", reason=result.end_reason.value, clients=browser._clients())
        else:
            blocker.clear()
        assert hosts.read_bytes() == baseline
        factory.kw["bind"].dispose()


if __name__ == "__main__":
    main()
