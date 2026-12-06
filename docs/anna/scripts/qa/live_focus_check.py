"""Локальная живая проверка. Без параметра --system-sites системный hosts не меняется.

Все БД, исходники помощника, отчёты и резервная копия остаются в docs/anna/drafts/qa/live.
"""

import argparse
import gc
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import uuid
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from app.core.db import init_db
from app.focus.blocker.hosts import HostsBlocker, flush_dns, is_admin, strip_owned, system_hosts_path
from app.focus.blocker.windows import WindowsBlocker
from app.focus.domain.models import EndReason
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.domain.sessions import SessionService

DOMAIN = "example.com"
ALLOWED_DOMAIN = "example.org"
ARTIFACTS = Path(__file__).resolve().parents[2] / "drafts" / "qa" / "live"
NO_WINDOW = subprocess.CREATE_NO_WINDOW


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def report(steps, name, **details):
    entry = {"step": name, **details}
    steps.append(entry)
    print(json.dumps(entry, ensure_ascii=False), flush=True)


def new_run():
    path = ARTIFACTS / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    path.mkdir(parents=True)
    return path


def build_helpers(run_dir):
    compiler = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    if not compiler.is_file():
        raise RuntimeError("Компилятор тестовой программы не найден")
    source = run_dir / "FocusCheckHelper.cs"
    source.write_text(
        "using System.Threading; class FocusCheckHelper { "
        "static void Main() { Thread.Sleep(120000); } }", encoding="ascii",
    )
    exe = run_dir / "FocusCheckHelper.exe"
    subprocess.run(
        [str(compiler), "/nologo", "/target:winexe", "/out:" + str(exe), str(source)],
        check=True, timeout=30, creationflags=NO_WINDOW,
    )
    allowed = run_dir / "AllowedCheckHelper.exe"
    allowed.write_bytes(exe.read_bytes())
    return exe, allowed


def programs_check(run_dir):
    """Настоящие дочерние процессы, временный hosts, ни одного внешнего DNS-вызова."""
    steps, children = [], []
    hosts = system_hosts_path()
    original_hash = hashlib.sha256(hosts.read_bytes()).hexdigest()
    temporary_hosts = run_dir / "hosts.test"
    temporary_hosts.write_bytes(b"# live test only\r\n127.0.0.1 localhost")
    exe, allowed_exe = build_helpers(run_dir)
    factory = init_db(run_dir / "programs.sqlite3")
    clock = {"now": datetime.now(UTC)}
    backend = WindowsBlocker(hosts=HostsBlocker(temporary_hosts, lambda: None))
    service = SessionService(factory, backend, lambda: clock["now"])
    profiles = ProfileService(factory)
    profile = profiles.create(ProfileDraft("Live program check", 5, apps=(str(exe),)))

    def spawn(path):
        child = subprocess.Popen([str(path)], creationflags=NO_WINDOW)
        children.append(child)
        # Проверка запуска: помощник должен оставаться живым до блокировки.
        time.sleep(0.25)
        assert child.poll() is None, "Тестовый помощник не запустился"
        return child

    try:
        allowed = spawn(allowed_exe)
        initial = spawn(exe)
        started = time.monotonic()
        info = service.start(service.preview(profile.id))
        initial.wait(timeout=3)
        seconds = round(time.monotonic() - started, 3)
        assert seconds <= 2, f"Первичное закрытие заняло {seconds} с"
        assert allowed.poll() is None, "Закрыта разрешённая тестовая программа"
        report(steps, "initial_process_block", ok=True, latency_seconds=seconds)

        repeated = spawn(exe)
        started = time.monotonic()
        time.sleep(0.75)
        service.tick()
        repeated.wait(timeout=3)
        seconds = round(time.monotonic() - started, 3)
        assert seconds <= 2, f"Повторное закрытие заняло {seconds} с"
        assert allowed.poll() is None
        report(steps, "repeated_process_block", ok=True, latency_seconds=seconds)

        ended = service.stop(info.id)
        assert ended.end_reason is EndReason.EARLY_SOFT
        released = spawn(exe)
        backend.poll()
        assert released.poll() is None
        report(steps, "early_stop_releases_program", ok=True)

        service.start(service.preview(profile.id))
        normal = spawn(exe)
        clock["now"] += timedelta(minutes=5)
        assert service.tick().end_reason is EndReason.COMPLETED
        backend.poll()
        assert normal.poll() is None, "После срока программа была закрыта"
        report(steps, "normal_end_releases_program", ok=True, clock="controlled")

        assert temporary_hosts.read_bytes() == b"# live test only\r\n127.0.0.1 localhost"
        assert hashlib.sha256(hosts.read_bytes()).hexdigest() == original_hash
        report(steps, "system_hosts_unchanged", ok=True)
        return steps
    finally:
        backend.clear()
        # Завершаем исключительно собственные Popen-объекты тестовых помощников.
        for child in children:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
        factory.kw["bind"].dispose()
        gc.collect()


def resolve(host):
    return sorted({item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})


def blocked(host):
    try:
        values = resolve(host)
    except socket.gaierror as exc:
        # Windows может не возвращать адреса для записей 0.0.0.0/::.
        # На чистом hosts такой ответ отменит прогон ещё до применения ограничений.
        if exc.errno in {11001, 11004}:
            return True
        raise
    return bool(values) and all(value in {"0.0.0.0", "::"} for value in values)


def https_status(host):
    # Прямое соединение через системное разрешение имён, без внешнего прокси.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open("https://" + host + "/", timeout=5) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        # HTTP 403 тоже означает, что соединение установлено и получен ответ.
        return exc.code
    except (OSError, urllib.error.URLError):
        return None


def cleanup(run_dir):
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    path = system_hosts_path()
    if manifest["hosts_path"] != str(path) or manifest["domain"] != DOMAIN:
        raise RuntimeError("Неверный манифест очистки")
    HostsBlocker(path).clear()
    # Даже если предыдущий процесс успел удалить блок, но завершился до flushdns.
    flush_dns()
    original = (run_dir / "hosts.before").read_bytes()
    result = {"own_blocks_removed": strip_owned(path.read_bytes()) == path.read_bytes(),
              "original_bytes_restored": path.read_bytes() == original}
    write_json(run_dir / "cleanup.json", result)
    return result


def guard(run_dir):
    """Отдельный процесс, который очищает блок при выходе проверяющего или по тайм-ауту."""
    import psutil

    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    parent = psutil.Process(manifest["parent_pid"])
    if abs(parent.create_time() - manifest["parent_created"]) > 0.01:
        raise RuntimeError("Проверяющий процесс уже завершился")
    write_json(run_dir / "guard.ready.json", {"pid": os.getpid()})
    deadline = time.monotonic() + 720
    while not (run_dir / "done.json").exists():
        if not parent.is_running() or time.monotonic() >= deadline:
            for _ in range(12):
                try:
                    cleanup(run_dir)
                    return
                except Exception as exc:
                    print("Cleanup retry: " + str(exc), flush=True)
                    time.sleep(3)
            raise RuntimeError("Резервная очистка не завершилась — используйте --cleanup")
        time.sleep(1)


def crash_worker(run_dir):
    """Сбой только отдельного процесса проверки после записи сессии."""
    factory = init_db(run_dir / "sites.sqlite3")
    profile = ProfileService(factory).list()[0]
    service = SessionService(factory, WindowsBlocker())
    service.start(service.preview(profile.id))
    os._exit(23)


def sites_check(run_dir):
    """Запускать только после согласования example.com и повышенных прав."""
    import psutil

    if not is_admin():
        raise RuntimeError("Нужен терминал от имени администратора")
    hosts = system_hosts_path()
    original = hosts.read_bytes()
    if strip_owned(original) != original:
        raise RuntimeError("В hosts уже есть блок TimeTracker: проверка отменена")
    if blocked(DOMAIN) or blocked(ALLOWED_DOMAIN):
        raise RuntimeError("Тестовые домены уже ограничены: проверка отменена")
    baseline = {host: https_status(host) for host in (DOMAIN, ALLOWED_DOMAIN)}
    if any(status is None for status in baseline.values()):
        raise RuntimeError("Тестовые сайты недоступны до блокировки: проверка отменена")
    steps = []
    report(steps, "baseline_https_responses", statuses=baseline)
    (run_dir / "hosts.before").write_bytes(original)
    write_json(run_dir / "manifest.json", {
        "hosts_path": str(hosts), "domain": DOMAIN, "parent_pid": os.getpid(),
        "parent_created": psutil.Process().create_time(),
    })
    guard_log = (run_dir / "guard.log").open("w", encoding="utf-8")
    watchdog = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--guard", str(run_dir)],
        creationflags=NO_WINDOW, stdout=guard_log, stderr=subprocess.STDOUT,
    )
    factory = None
    try:
        deadline = time.monotonic() + 5
        while not (run_dir / "guard.ready.json").exists():
            if watchdog.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Резервный очиститель не запустился; hosts не изменён")
            time.sleep(0.1)
        factory = init_db(run_dir / "sites.sqlite3")
        profiles = ProfileService(factory)
        profile = profiles.create(ProfileDraft("Live site check", 5, sites=(DOMAIN,)))
        service = SessionService(factory, WindowsBlocker())
        info = service.start(service.preview(profile.id))
        assert blocked(DOMAIN) and blocked("www." + DOMAIN) and blocked("m." + DOMAIN)
        assert not blocked(ALLOWED_DOMAIN)
        assert https_status(DOMAIN) is None and https_status(ALLOWED_DOMAIN) == baseline[ALLOWED_DOMAIN]
        report(steps, "site_block_and_allowed_domain", ok=True, control_https_status=baseline[ALLOWED_DOMAIN])
        service.stop(info.id)
        assert hosts.read_bytes() == original and not blocked(DOMAIN)
        assert https_status(DOMAIN) == baseline[DOMAIN]
        report(steps, "early_stop_restores_hosts_and_resolution", ok=True)

        info = service.start(service.preview(profile.id))
        next_update = time.monotonic()
        while service.active() is not None:
            service.tick()
            if time.monotonic() >= next_update:
                print("Ожидание обычного окончания 5-минутной сессии…", flush=True)
                next_update = time.monotonic() + 25
            time.sleep(0.5)
        assert service.get(info.id).end_reason is EndReason.COMPLETED
        assert hosts.read_bytes() == original and not blocked(DOMAIN)
        assert https_status(DOMAIN) == baseline[DOMAIN]
        report(steps, "normal_end_after_five_minutes", ok=True)

        child = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--crash-worker", str(run_dir)],
            creationflags=NO_WINDOW, timeout=30,
        )
        assert child.returncode == 23 and blocked(DOMAIN)
        recovered = SessionService(factory, WindowsBlocker()).recover()
        assert recovered.end_reason is EndReason.RECOVERED
        assert hosts.read_bytes() == original and not blocked(DOMAIN)
        assert https_status(DOMAIN) == baseline[DOMAIN]
        report(steps, "restart_recovery_restores_hosts_and_resolution", ok=True)
        return steps
    finally:
        # Без перезаписи чужих строк: clear удаляет только блок приложения.
        cleanup_result = cleanup(run_dir)
        write_json(run_dir / "done.json", cleanup_result)
        watchdog.wait(timeout=5)
        guard_log.close()
        if factory:
            factory.kw["bind"].dispose()
        gc.collect()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--system-sites", action="store_true")
    mode.add_argument("--guard", type=Path)
    mode.add_argument("--crash-worker", type=Path)
    mode.add_argument("--cleanup", type=Path)
    args = parser.parse_args()
    for task, action in ((args.guard, guard), (args.crash_worker, crash_worker), (args.cleanup, cleanup)):
        if task:
            run_dir = task.resolve()
            if not run_dir.is_relative_to(ARTIFACTS.resolve()):
                raise RuntimeError("Рабочая папка должна находиться в docs/anna/drafts/qa/live")
            action(run_dir)
            return
    run_dir = new_run()
    print("Run directory: " + str(run_dir), flush=True)
    try:
        steps = sites_check(run_dir) if args.system_sites else programs_check(run_dir)
        write_json(run_dir / "report.json", {"ok": True, "steps": steps})
    except Exception as exc:
        write_json(run_dir / "report.json", {"ok": False, "error": str(exc)})
        raise


if __name__ == "__main__":
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8")
    main()
