"""Живая проверка только собственных помощников; глобальный список процессов не используется."""

import gc
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

import psutil

from app.core.db import init_db
from app.focus.blocker.hosts import HostsBlocker
from app.focus.blocker.processes import ProcessBlocker
from app.focus.blocker.windows import WindowsBlocker
from app.focus.domain.models import ListMode
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.domain.sessions import SessionService

root = Path(__file__).resolve().parents[4]
run = root / "docs/anna/drafts/qa/live" / f"white-apps-{uuid4().hex[:8]}"
assert run.resolve().is_relative_to(root)
run.mkdir()
source = run / "Helper.cs"
source.write_text(
    "class Helper { static void Main() { System.Threading.Thread.Sleep(120000); } }",
    encoding="utf-8",
)
allowed_exe = run / "AllowedHelper.exe"
denied_exe = run / "DeniedHelper.exe"
csc = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
subprocess.run(
    [str(csc), "/nologo", "/target:exe", f"/out:{allowed_exe}", str(source)],
    check=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
)
shutil.copyfile(allowed_exe, denied_exe)
children = []
factory = None
service = None
report = {"ok": False, "scope": "only own Popen helper PIDs; temporary hosts and DB"}


def spawn(path):
    child = subprocess.Popen([str(path)], creationflags=subprocess.CREATE_NO_WINDOW)
    children.append(child)
    return child


def own_processes():
    # Единственная область контроля — созданные здесь помощники. Других процессов нет.
    for child in children:
        if child.poll() is None:
            try:
                process = psutil.Process(child.pid)
                # Повторно проверить исходный Popen HANDLE: не принять переиспользованный PID
                # другого процесса за нашего помощника между первой проверкой и psutil.
                if child.poll() is None:
                    yield process
            except psutil.NoSuchProcess:
                pass


def wait_closed(child, seconds=3):
    deadline = time.monotonic() + seconds
    while child.poll() is None and time.monotonic() < deadline:
        service.tick()
        time.sleep(0.05)
    assert child.poll() is not None


try:
    path = run / "hosts"
    original = b"# QA temporary hosts\r\n127.0.0.1 localhost"
    path.write_bytes(original)
    backend = WindowsBlocker(
        HostsBlocker(path, lambda: None), ProcessBlocker(processes=own_processes), lambda: False
    )
    factory = init_db(run / "test.db")
    profile = ProfileService(factory).create(ProfileDraft(
        "Проверка белого списка программ", 5, apps=(str(allowed_exe),), app_mode=ListMode.WHITE
    ))
    service = SessionService(factory, backend)
    allowed = spawn(allowed_exe)
    denied = spawn(denied_exe)
    started = time.monotonic()
    info = service.start(service.preview(profile.id))
    wait_closed(denied)
    report["initial_close_seconds"] = round(time.monotonic() - started, 3)
    assert allowed.poll() is None
    again = spawn(denied_exe)
    started = time.monotonic()
    wait_closed(again)
    report["relaunch_close_seconds"] = round(time.monotonic() - started, 3)
    assert allowed.poll() is None
    service.stop(info.id)
    released = spawn(denied_exe)
    time.sleep(0.3)
    backend.poll()
    assert released.poll() is None
    assert allowed.poll() is None
    report["allowed_survived"] = True
    report["denied_runs_after_stop"] = True
    assert service.history()[0].limits.app_mode is ListMode.WHITE
    assert path.read_bytes() == original
    report["temporary_hosts_unchanged"] = True
    report["ok"] = True
finally:
    try:
        if service is not None:
            service.recover()
    except Exception as exc:
        report["cleanup_error"] = str(exc)
        report["ok"] = False
    for child in children:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=5)
    report["helpers_cleaned"] = all(p.poll() is not None for p in children)
    if factory is not None:
        factory.kw["bind"].dispose()
    gc.collect()
    (run / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    print(run / "report.json")
