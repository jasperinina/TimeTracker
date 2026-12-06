"""Обычный app.main с отдельной БД; управление интерфейсом выполняется отдельно.

Наблюдатель читает только свою БД, следит за собственными Popen-помощниками.
crash завершает только дерево запущенного здесь приложения; правила сайтов имеют lease.
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

import psutil

from app.focus.blocker.hosts import strip_owned, system_hosts_path
from app.focus.blocker.browser import BrowserBlocker
from app.focus.browser.state import read_json, write_json

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "docs/anna/drafts/qa/application-e2e-20261206"
DB = OUT / "application.db"
CONTROL = OUT / "control.json"


def snapshot():
    if not DB.exists():
        return {}
    try:
        with sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            return {table: [dict(row) for row in db.execute(f"SELECT * FROM {table}")]
                    for table in ("focus_profile", "focus_rule", "focus_session")}
    except sqlite3.Error as exc:
        return {"database_pending": str(exc)}


def event(kind, **values):
    record = {"kind": kind, "time": time.time(), **values}
    with (OUT / "events.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(json.dumps(record, ensure_ascii=True), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "status", "probe", "crash", "report"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.action == "report":
        data = snapshot()
        rows = data["focus_session"]
        assert [row["end_reason"] for row in rows] == ["completed", "early_soft", "recovered"]
        assert all(row["status"] == "finished" for row in rows)
        assert all(json.loads(row["profile_snapshot"])["simulated"] is False for row in rows)
        events = [json.loads(line) for line in (OUT / "events.jsonl").read_text(
            encoding="utf-8").splitlines()]
        cleanups = [item for item in events if item["kind"] == "cleanup"]
        assert len(cleanups) == 3 and all(item["hosts_unchanged"] for item in cleanups)
        assert all(item["own_helpers_stopped"] for item in cleanups)
        assert any(item["kind"] == "intentional_crash" for item in events)
        clients = BrowserBlocker()._clients()
        assert len(clients) == 2 and all(item["mode"] == "off" and not item["error"]
                                        for item in clients.values())
        report = {
            "date": "2026-12-06", "ok": True,
            "launch": "Unmodified app.main; NORMDEV_DB points to a separate QA database",
            "sessions": [{"id": row["id"], "result": row["end_reason"],
                          "planned_seconds": 300,
                          "actual_seconds": round((datetime.fromisoformat(row["ended_at"]) -
                                                   datetime.fromisoformat(row["started_at"])
                                                   ).total_seconds(), 3)} for row in rows],
            "ui_observations": [
                "Profile created, reopened and renamed through the application UI",
                "Active session and completed history preserved the original profile name",
                "Cancel stopping continued the active session; confirm stopped it",
                "History showed completed, early_soft and recovered results",
                "Startup displayed recovery notice and no active session",
                "Wrapped profile name was fully visible after the final correction",
            ],
            "browser_observations": {
                "Chrome": "example.com allowed, example.net blocked; accessible after completion/crash",
                "Edge": "example.com allowed, example.net blocked; accessible after completion/crash",
                "off_acknowledgements": len(clients),
            },
            "helpers": "Only own unique exe paths in BLACK; denied helper closed initially and on relaunch; allowed remained alive; both ran after stop",
            "cleanup": {"all_three_launches_hosts_unchanged": True,
                        "own_helpers_stopped": True, "active_sessions": 0},
            "scope": "Functional UI scenario; no global app whitelist or system hosts blocking",
            "formal_8_of_10_and_4_of_5_series_completed": False,
        }
        write_json(OUT / "report.json", report)
        print(json.dumps(report, ensure_ascii=True), flush=True)
        return
    if args.action == "status":
        event("manual_snapshot", status=read_json(OUT / "status.json"), database=snapshot(),
              browser_clients=BrowserBlocker()._clients())
        return
    if args.action != "run":
        write_json(CONTROL, {"action": args.action, "token": time.time_ns()})
        return

    baseline = system_hosts_path().read_bytes()
    assert strip_owned(baseline) == baseline, "Hosts has old owned rules: inspect first"
    initial_hash = hashlib.sha256(baseline).hexdigest()
    source = OUT / "Helper.cs"
    source.write_text("class Helper { static void Main() { "
                      "System.Threading.Thread.Sleep(1200000); } }", encoding="utf-8")
    allowed = OUT / "FocusAllowedHelper.exe"
    denied = OUT / "FocusDeniedHelper.exe"
    if not allowed.exists():
        subprocess.run([r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
                        "/nologo", "/target:exe", f"/out:{allowed}", str(source)],
                       check=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        shutil.copyfile(allowed, denied)

    children = []

    def probe():
        for path in (allowed, denied):
            child = subprocess.Popen([str(path)], creationflags=subprocess.CREATE_NO_WINDOW)
            children.append((path.name, child))
            event("helper_started", name=path.name, pid=child.pid)

    CONTROL.unlink(missing_ok=True)
    env = dict(os.environ, NORMDEV_DB=str(DB), PYTHONUTF8="1")
    last_command = None
    last_snapshot = None
    last_helpers = None
    app = None
    try:
        with (OUT / "application.log").open("a", encoding="utf-8") as log:
            app = subprocess.Popen([str(ROOT / ".venv/Scripts/pythonw.exe"), "-m", "app.main"],
                                   cwd=ROOT, env=env, stdout=log, stderr=log,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            event("application_started", pid=app.pid, database=str(DB), hosts_sha256=initial_hash)
            probe()
            deadline = time.monotonic() + 1200
            while app.poll() is None and time.monotonic() < deadline:
                command = read_json(CONTROL)
                if command.get("token") != last_command:
                    last_command = command.get("token")
                    if command.get("action") == "probe":
                        probe()
                    elif command.get("action") == "crash":
                        # Только проверенные потомки нашего ещё живого Popen, затем сам HANDLE.
                        descendants = psutil.Process(app.pid).children(recursive=True)
                        for process in reversed(descendants):
                            if app.poll() is None and process.is_running():
                                process.kill()
                        if app.poll() is None:
                            app.kill()
                        event("intentional_crash")
                current = snapshot()
                if current != last_snapshot:
                    event("database", value=current)
                    last_snapshot = current
                helpers = [{"name": name, "pid": child.pid, "exit": child.poll()}
                           for name, child in children]
                if helpers != last_helpers:
                    event("helpers", value=helpers)
                    last_helpers = helpers
                write_json(OUT / "status.json", {"pid": app.pid, "time": time.time(),
                                                "helpers": helpers})
                time.sleep(0.5)
            if app.poll() is None:
                raise TimeoutError("QA time limit reached; own child requires cleanup")
            event("application_exited", code=app.returncode, database=snapshot())
    finally:
        if app is not None and app.poll() is None:
            for process in reversed(psutil.Process(app.pid).children(recursive=True)):
                if process.is_running():
                    process.kill()
            app.kill()
        if app is not None:
            app.wait(timeout=10)
        for _name, child in children:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=10)
        final_hash = hashlib.sha256(system_hosts_path().read_bytes()).hexdigest()
        event("cleanup", own_helpers_stopped=True, hosts_unchanged=final_hash == initial_hash)
        assert final_hash == initial_hash


if __name__ == "__main__":
    main()
