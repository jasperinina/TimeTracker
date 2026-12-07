"""Измерения на собственных процессах и управление сериями сайтов.

Программы: настоящий psutil/Win32, перечисляются только исходные Popen.
Сайты: управление только backend; браузер проверяется отдельно через его UI.
"""

import argparse
import gc
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

import psutil

from app.core.db import init_db
from app.focus.blocker.browser import BrowserBlocker
from app.focus.blocker.hosts import HostsBlocker, is_admin, strip_owned, system_hosts_path
from app.focus.blocker.processes import ProcessBlocker
from app.focus.blocker.windows import WindowsBlocker
from app.focus.browser.state import read_json, write_json
from app.focus.domain.models import ListMode
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.domain.sessions import SessionService
from app.focus.startup import acquire_app_lock

OUT = ROOT / "docs/anna/drafts/qa/measurements-20261207"


def store(name, value):
    write_json(OUT / name, value)


def programs():
    lock = acquire_app_lock()
    original = system_hosts_path().read_bytes()
    children = []
    factory = None
    service = None
    report = {"date": "2026-12-07", "ok": False, "trials": [], "cleanup": [],
              "scope": "Only own Popen handles, real Win32/psutil, temporary hosts/database",
              "grain": "10 paired launch attempts per mode; the same two exe paths are reused"}
    try:
        source = OUT / "MeasurementHelper.cs"
        source.write_text("class Helper { static void Main() { "
                          "System.Threading.Thread.Sleep(120000); } }", encoding="ascii")
        allowed = OUT / "MeasurementAllowed.exe"
        denied = OUT / "MeasurementDenied.exe"
        subprocess.run([r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
                        "/nologo", "/target:winexe", f"/out:{allowed}", str(source)],
                       check=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        shutil.copyfile(allowed, denied)

        def spawn(path):
            child = subprocess.Popen([str(path)], creationflags=subprocess.CREATE_NO_WINDOW)
            children.append(child)
            return child

        def own_processes():
            for child in children:
                if child.poll() is None:
                    try:
                        process = psutil.Process(child.pid)
                        if child.poll() is None:
                            yield process
                    except psutil.NoSuchProcess:
                        pass

        hosts = OUT / "program-hosts"
        hosts.write_bytes(b"# Isolated process measurements\r\n")
        backend = WindowsBlocker(hosts=HostsBlocker(hosts, lambda: None),
                                 processes=ProcessBlocker(processes=own_processes),
                                 browser=BrowserBlocker(OUT / "isolated-bridge"))
        factory = init_db(OUT / f"programs-{time.time_ns()}.db")
        profiles = ProfileService(factory)
        service = SessionService(factory, backend)
        for mode in (ListMode.BLACK, ListMode.WHITE):
            profile = profiles.create(ProfileDraft(
                f"Измерение {mode.value}", 5,
                apps=(str(allowed if mode is ListMode.WHITE else denied),), app_mode=mode))
            for attempt in range(1, 11):
                yes, no = spawn(allowed), spawn(denied)
                time.sleep(0.2)
                baseline = yes.poll() is None and no.poll() is None
                assert baseline, "Helper baseline failed"
                started = time.monotonic()
                info = service.start(service.preview(profile.id))
                deadline = started + 3
                while no.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.1)
                    service.tick()
                time.sleep(0.2)
                report["trials"].append({
                    "id": f"APP-{mode.value}-{attempt:02}", "mode": mode.value,
                    "attempt": attempt, "baseline": baseline,
                    "forbidden_blocked": no.poll() is not None,
                    "allowed_accessible": yes.poll() is None,
                    "seconds": round(time.monotonic() - started, 4),
                    "allowed_path": str(allowed), "forbidden_path": str(denied),
                })
                before_stop = time.monotonic()
                ended = service.stop(info.id)
                released = spawn(denied)
                time.sleep(0.25)
                backend.poll()
                report["cleanup"].append({
                    "mode": mode.value, "attempt": attempt,
                    "seconds": round(time.monotonic() - before_stop, 4),
                    "released": released.poll() is None,
                    "reason": ended.end_reason.value,
                })
                for child in (yes, no, released):
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=5)
                store("programs.json", report)
            print(json.dumps({"mode": mode.value, "attempts": 10,
                              "blocked": sum(t["forbidden_blocked"] for t in report["trials"]
                                             if t["mode"] == mode.value),
                              "allowed": sum(t["allowed_accessible"] for t in report["trials"]
                                             if t["mode"] == mode.value)}), flush=True)
        report["ok"] = all(t["forbidden_blocked"] and t["allowed_accessible"]
                           for t in report["trials"])
    finally:
        if service:
            service.recover()
        for child in children:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
        if factory:
            factory.kw["bind"].dispose()
        report["helpers_cleaned"] = all(child.poll() is not None for child in children)
        report["system_hosts_unchanged"] = system_hosts_path().read_bytes() == original
        report["hosts_sha256"] = hashlib.sha256(original).hexdigest()
        store("programs.json", report)
        lock.unlock()
        gc.collect()
    print(json.dumps({"ok": report["ok"], "helpers_cleaned": report["helpers_cleaned"]}), flush=True)


def sites(mode):
    """До 15 минут на явные команды start/stop, не нажимает кнопки браузера."""
    lock = acquire_app_lock()
    original = system_hosts_path().read_bytes()
    assert strip_owned(original) == original, "Old owned hosts rules must be inspected first"
    black = mode == "black"
    if black and not is_admin():
        lock.unlock()
        raise RuntimeError("Black sites series requires Windows administrator permission")
    guard_process = None
    guard_log = None
    done = OUT / "black-done.json"
    if black:
        (OUT / "black-hosts.before").write_bytes(original)
        done.unlink(missing_ok=True)
        (OUT / "guard-ready.json").unlink(missing_ok=True)
        store("guard-manifest.json", {"pid": os.getpid(),
              "created": psutil.Process().create_time(), "domain": "example.net",
              "hosts": str(system_hosts_path())})
        guard_log = (OUT / "guard.log").open("w", encoding="utf-8")
        guard_process = subprocess.Popen(
            [str(ROOT / ".venv/Scripts/pythonw.exe"), str(Path(__file__).resolve()), "guard"],
            creationflags=subprocess.CREATE_NO_WINDOW, stdout=guard_log, stderr=guard_log)
        deadline = time.monotonic() + 10
        while not (OUT / "guard-ready.json").exists():
            if guard_process.poll() is not None or time.monotonic() > deadline:
                lock.unlock()
                raise RuntimeError("Cleanup guard did not start; hosts untouched")
            time.sleep(0.1)
    hosts = system_hosts_path() if black else OUT / "site-hosts"
    if not black:
        hosts.write_bytes(b"# Extension series, temporary hosts\r\n")
    backend = WindowsBlocker(hosts=HostsBlocker(hosts), browser=BrowserBlocker())
    factory = init_db(OUT / f"sites-{mode}-{time.time_ns()}.db")
    service = SessionService(factory, backend)
    profile = ProfileService(factory).create(ProfileDraft(
        "Измерения сайтов", 15, sites=("example.net" if black else "example.com",),
        site_mode=ListMode.BLACK if black else ListMode.WHITE))
    command = OUT / "site-command.json"
    command.unlink(missing_ok=True)
    store("site-state.json", {"state": "ready", "mode": mode, "time": time.time()})
    print(json.dumps({"state": "ready", "mode": mode}), flush=True)
    last_token = None
    try:
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            value = read_json(command)
            if value.get("token") != last_token:
                last_token = value.get("token")
                action = value.get("action")
                start = time.monotonic()
                if action == "start":
                    info = service.start(service.preview(profile.id))
                    store("site-state.json", {"state": "active", "mode": mode,
                          "id": info.id, "command_token": last_token, "time": time.time(),
                          "browser_clients": backend.browser._clients()})
                elif action == "stop":
                    active = service.active()
                    if active:
                        service.stop(active.id)
                    store("site-state.json", {"state": "off", "mode": mode,
                          "command_token": last_token, "time": time.time(),
                          "clear_seconds": time.monotonic() - start})
                elif action == "exit":
                    break
            service.tick()
            time.sleep(0.5)
    finally:
        try:
            service.recover()
            factory.kw["bind"].dispose()
            same = system_hosts_path().read_bytes() == original
            store(f"sites-{mode}-cleanup.json", {"hosts_unchanged": same,
                  "sha256": hashlib.sha256(original).hexdigest(), "time": time.time()})
            store("site-state.json", {"state": "exited", "mode": mode, "hosts_unchanged": same})
            assert same
            if black:
                store("black-done.json", {"clean": True})
                guard_process.wait(timeout=10)
        finally:
            if guard_log:
                guard_log.close()
            lock.unlock()


def guard():
    """Очистка после исчезновения только собственного проверяющего процесса."""
    manifest = read_json(OUT / "guard-manifest.json")
    assert manifest["domain"] == "example.net" and manifest["hosts"] == str(system_hosts_path())
    parent = psutil.Process(manifest["pid"])
    assert abs(parent.create_time() - manifest["created"]) < 0.01
    store("guard-ready.json", {"pid": os.getpid()})
    deadline = time.monotonic() + 960
    while not (OUT / "black-done.json").exists():
        if not parent.is_running():
            break
        if time.monotonic() > deadline:
            # Не обращаться к PID, если он уже переиспользован.
            if parent.is_running() and abs(parent.create_time() - manifest["created"]) < 0.01:
                parent.kill()
                parent.wait(timeout=5)
            break
        time.sleep(1)
    else:
        return
    try:
        cleanup_lock = acquire_app_lock()
    except Exception:
        # Новый экземпляр уже владеет правилами и выполнит собственное recover.
        store("guard-result.json", {"new_owner_present": True})
        return
    try:
        HostsBlocker(system_hosts_path()).clear()
        store("guard-result.json", {"own_rules_cleared": True,
              "original_bytes_restored": system_hosts_path().read_bytes() ==
              (OUT / "black-hosts.before").read_bytes()})
    finally:
        cleanup_lock.unlock()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("programs", "white", "black", "start", "stop", "exit", "status", "preflight", "guard"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.action == "guard":
        guard()
    elif args.action == "preflight":
        print(json.dumps({"is_admin": is_admin(), "clients": len(BrowserBlocker()._clients()),
                          "hosts_clean": strip_owned(system_hosts_path().read_bytes()) == system_hosts_path().read_bytes()}))
    elif args.action == "programs":
        programs()
    elif args.action in ("white", "black"):
        sites(args.action)
    elif args.action == "status":
        print(json.dumps(read_json(OUT / "site-state.json")), flush=True)
    else:
        store("site-command.json", {"action": args.action, "token": time.time_ns()})


if __name__ == "__main__":
    main()
