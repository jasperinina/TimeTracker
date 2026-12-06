"""Наблюдение за согласованным тестом, без изменения hosts и состояния процессов."""

import hashlib
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

import psutil

sys.stdout.reconfigure(encoding="utf-8")
root = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(root))
from app.focus.blocker.hosts import system_hosts_path

run = root / "docs/anna/drafts/qa/live/20261204-103128-0f70f09f"
print("Current UTC:", datetime.now(UTC).isoformat())
for name, pid_key in (("manifest.json", "parent_pid"), ("guard.ready.json", "pid")):
    data = json.loads((run / name).read_text(encoding="utf-8"))
    print(name, "process running:", psutil.pid_exists(data[pid_key]))
with sqlite3.connect("file:" + (run / "sites.sqlite3").as_posix() + "?mode=ro", uri=True) as db:
    print("Sessions:", db.execute(
        "select id,started_at,planned_end_at,ended_at,end_reason,status from focus_session"
    ).fetchall())
for name in ("report.json", "cleanup.json", "guard.log"):
    path = run / name
    print(name, path.read_text(encoding="utf-8") if path.exists() else "pending")
print("Hosts SHA256:", hashlib.sha256(system_hosts_path().read_bytes()).hexdigest())
print((root / "docs/anna/drafts/qa/live-sites-launch.log").read_text(encoding="utf-8")[-4000:])
