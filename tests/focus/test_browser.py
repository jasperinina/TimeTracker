import io
import struct
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.db import init_db
from app.focus.blocker.base import MemoryBlocker
from app.focus.blocker.browser import BrowserBlocker
from app.focus.blocker.hosts import HostsBlocker
from app.focus.blocker.windows import WindowsBlocker
from app.focus.browser.host import read_message, send_message
from app.focus.browser.install import prepare_files
from app.focus.browser.state import HOST_NAME, policy_message, read_json, write_json
from app.focus.domain.errors import BlockerError, ValidationError
from app.focus.domain.models import EndReason, ListMode
from app.focus.domain.profiles import ProfileDraft, ProfileService
from app.focus.domain.sessions import SessionService
from app.focus.ui.section import FocusSection
from app.focus.ui.sessions import StartSessionDialog
from tests.focus.test_processes import make_blocker


class BrowserPeer:
    def __init__(self, path):
        self.path = path
        self.client = path / "clients" / f"{uuid4().hex}.json"
        self.now = 100.0
        self.reject = False
        self.offline = False
        self.sync()

    def sync(self, _delay=0):
        if self.offline:
            self.client.unlink(missing_ok=True)
            return
        message = policy_message(self.path / "policy.json", self.now)
        write_json(
            self.client,
            {
                "revision": message["revision"],
                "mode": message["mode"],
                "seen": self.now,
                "error": "test rejected" if self.reject else "",
            },
        )

    def blocker(self):
        return BrowserBlocker(self.path, now=lambda: self.now, sleep=self.sync, timeout=0.1)


def test_bridge_requires_connected_extension_and_does_not_publish_before_validation(tmp_path):
    blocker = BrowserBlocker(tmp_path)
    with pytest.raises(BlockerError, match="Подключите расширение"):
        blocker.apply(("example.com",))
    assert not (tmp_path / "policy.json").exists()


def test_apply_poll_clear_and_expired_lease(tmp_path):
    peer = BrowserPeer(tmp_path)
    blocker = peer.blocker()
    blocker.apply(("https://www.Example.com/page",))
    message = policy_message(tmp_path / "policy.json", peer.now)
    assert message["mode"] == "white"
    assert message["sites"] == ["example.com"]
    peer.now += 2
    peer.sync()
    blocker.poll()
    assert read_json(tmp_path / "policy.json")["expires"] == peer.now + 8
    assert policy_message(tmp_path / "policy.json", peer.now + 9)["mode"] == "off"
    blocker.clear()
    assert read_json(peer.client)["mode"] == "off"
    blocker.clear()
    assert read_json(peer.client)["mode"] == "off"


def test_browser_restart_and_new_profile_receive_current_policy(tmp_path):
    peer = BrowserPeer(tmp_path)
    blocker = peer.blocker()
    blocker.apply(("example.com",))
    write_json(peer.client, {"seen": peer.now, "revision": "", "mode": "off"})
    blocker.poll()
    assert read_json(peer.client)["mode"] == "white"


def test_lost_connection_or_rejected_policy_never_claim_success(tmp_path):
    peer = BrowserPeer(tmp_path)
    peer.reject = True
    blocker = peer.blocker()
    with pytest.raises(BlockerError, match="не подтвердило"):
        blocker.apply(("example.com",))
    peer.reject = False
    blocker.clear()
    blocker.apply(("example.com",))
    peer.offline = True
    peer.sync()
    with pytest.raises(BlockerError, match="Связь"):
        blocker.poll()
    blocker.clear()
    assert policy_message(tmp_path / "policy.json", peer.now)["mode"] == "off"


def test_recovery_clears_previous_process_policy_without_active_in_memory_state(tmp_path):
    peer = BrowserPeer(tmp_path)
    peer.blocker().apply(("example.com",))
    peer.blocker().clear()
    assert read_json(peer.client)["mode"] == "off"


def test_idle_clear_has_no_side_effects(tmp_path):
    BrowserBlocker(tmp_path).clear()
    assert list(tmp_path.iterdir()) == []


def test_browser_black_mode_ack_poll_expiry_and_switch_to_white(tmp_path):
    peer = BrowserPeer(tmp_path)
    blocker = peer.blocker()
    blocker.apply(("example.net",), mode=ListMode.BLACK)
    first = policy_message(tmp_path / "policy.json", peer.now)
    assert first["mode"] == "black" and first["sites"] == ["example.net"]
    assert read_json(peer.client)["mode"] == "black"
    peer.now += 2
    peer.sync()
    blocker.poll()
    assert read_json(tmp_path / "policy.json")["expires"] == peer.now + 8
    assert policy_message(tmp_path / "policy.json", peer.now + 9)["mode"] == "off"
    blocker.apply(("example.com",))
    second = policy_message(tmp_path / "policy.json", peer.now)
    assert second["mode"] == "white" and second["revision"] != first["revision"]
    blocker.clear()
    assert read_json(peer.client)["mode"] == "off"


def test_unknown_browser_mode_keeps_existing_policy(tmp_path):
    peer = BrowserPeer(tmp_path)
    blocker = peer.blocker()
    blocker.apply(("example.com",))
    before = (tmp_path / "policy.json").read_bytes()
    with pytest.raises(BlockerError, match="Неизвестный режим"):
        blocker.apply(("example.net",), mode="invalid")
    assert (tmp_path / "policy.json").read_bytes() == before


@pytest.mark.parametrize("end", ["stop", "tick", "recover"])
def test_black_sites_apply_hosts_and_browser_then_remove_both(tmp_path, session_factory, end):
    peer = BrowserPeer(tmp_path / "bridge")
    path = tmp_path / "hosts"
    original = b"# user entry"
    path.write_bytes(original)
    backend = WindowsBlocker(
        HostsBlocker(path, lambda: None), make_blocker(), lambda: True, browser=peer.blocker()
    )
    clock = {"now": datetime(2026, 12, 7, tzinfo=UTC)}
    service = SessionService(session_factory, backend, lambda: clock["now"])
    profile = ProfileService(session_factory).create(
        ProfileDraft("Чёрные сайты", 5, sites=("example.net",))
    )
    info = service.start(service.preview(profile.id))
    assert b"0.0.0.0 example.net" in path.read_bytes()
    assert read_json(peer.client)["mode"] == "black"
    assert backend.warnings == ()
    clock["now"] += timedelta(seconds=300 if end == "tick" else 60)
    result = service.stop(info.id) if end == "stop" else getattr(service, end)()
    assert result.end_reason in (EndReason.COMPLETED, EndReason.EARLY_SOFT, EndReason.RECOVERED)
    assert read_json(peer.client)["mode"] == "off"
    assert path.read_bytes() == original


def test_black_sites_attach_browser_opened_after_session_start(tmp_path):
    bridge = tmp_path / "bridge"
    path = tmp_path / "hosts"
    path.write_bytes(b"# user entry")
    backend = WindowsBlocker(
        HostsBlocker(path, lambda: None),
        make_blocker(),
        lambda: True,
        browser=BrowserBlocker(bridge),
    )
    from app.focus.blocker.base import Limits

    backend.apply(Limits(sites=("example.net",)))
    assert "Расширение браузера не подключено" in backend.warnings[0]
    peer = BrowserPeer(bridge)
    backend.browser = peer.blocker()
    backend.poll()
    assert read_json(peer.client)["mode"] == "black"
    assert backend.warnings == ()
    backend.clear()
    assert read_json(peer.client)["mode"] == "off"
    assert path.read_bytes() == b"# user entry"


def test_black_browser_failure_rolls_back_hosts_and_session(tmp_path, session_factory):
    peer = BrowserPeer(tmp_path / "bridge")
    peer.reject = True
    path = tmp_path / "hosts"
    path.write_bytes(b"# user entry")
    backend = WindowsBlocker(
        HostsBlocker(path, lambda: None), make_blocker(), lambda: True, browser=peer.blocker()
    )
    service = SessionService(session_factory, backend)
    profile = ProfileService(session_factory).create(
        ProfileDraft("Чёрные сайты", 5, sites=("example.net",))
    )
    with pytest.raises(BlockerError):
        service.start(service.preview(profile.id))
    assert service.active() is None
    assert path.read_bytes() == b"# user entry"
    assert read_json(peer.path / "policy.json")["mode"] == "off"


def test_black_browser_does_not_bypass_admin_requirement(tmp_path):
    from app.focus.blocker.base import Limits

    peer = BrowserPeer(tmp_path / "bridge")
    path = tmp_path / "hosts"
    path.write_bytes(b"# user entry")
    backend = WindowsBlocker(
        HostsBlocker(path, lambda: None), make_blocker(), lambda: False, browser=peer.blocker()
    )
    with pytest.raises(BlockerError, match="администратора"):
        backend.apply(Limits(sites=("example.net",)))
    assert not (peer.path / "policy.json").exists()
    assert path.read_bytes() == b"# user entry"


@pytest.mark.parametrize(
    "patch",
    [
        {"sites": []},
        {"sites": ["example.com/escape"]},
        {"sites": "example.com"},
        {"expires": 99},
        {"expires": 1000},
        {"mode": "unknown"},
        {"revision": "broken"},
    ],
)
def test_bad_policy_releases_restrictions(tmp_path, patch):
    value = {
        "version": 1,
        "revision": uuid4().hex,
        "mode": "white",
        "sites": ["example.com"],
        "expires": 108,
    }
    write_json(tmp_path / "policy.json", {**value, **patch})
    assert policy_message(tmp_path / "policy.json", 100)["mode"] == "off"


def test_native_protocol_roundtrip_and_rejects_bad_frames():
    stream = io.BytesIO()
    value = {"type": "ack", "text": "Кириллица"}
    send_message(stream, value)
    stream.seek(0)
    assert read_message(stream) == value
    assert read_message(stream) is None
    for data in (b"a", struct.pack("=I", 100_000), struct.pack("=I", 10) + b"{}"):
        with pytest.raises(ValueError):
            read_message(io.BytesIO(data))


def test_install_files_keep_both_browser_ids_and_do_not_register_anything(tmp_path):
    manifest = prepare_files("a" * 32, tmp_path, Path(sys.executable), Path.cwd())
    prepare_files("b" * 32, tmp_path, Path(sys.executable), Path.cwd())
    value = read_json(manifest)
    assert value["name"] == HOST_NAME
    assert value["allowed_origins"] == [
        f"chrome-extension://{'a' * 32}/",
        f"chrome-extension://{'b' * 32}/",
    ]
    assert "-u -m app.focus.browser.host %*" in (tmp_path / "native-host.cmd").read_text(
        encoding="utf-8"
    )
    before = manifest.read_bytes()
    with pytest.raises(ValueError):
        prepare_files("bad-id", tmp_path, Path(sys.executable), Path.cwd())
    assert manifest.read_bytes() == before


def test_sites_profile_snapshot_reopen_and_legacy_default(session_factory, db_path):
    profiles = ProfileService(session_factory)
    profile = profiles.create(
        ProfileDraft("Учёба", 5, sites=("example.com",), site_mode=ListMode.WHITE)
    )
    factory = init_db(db_path)
    try:
        assert ProfileService(factory).get(profile.id).site_mode is ListMode.WHITE
    finally:
        factory.kw["bind"].dispose()
    sessions = SessionService(session_factory, MemoryBlocker())
    plan = sessions.preview(profile.id)
    profiles.update(profile.id, ProfileDraft("Другое", 25, sites=("other.example",)))
    info = sessions.start(plan)
    assert info.limits.site_mode is ListMode.WHITE
    assert info.limits.sites == ("example.com",)
    sessions.stop(info.id)
    assert sessions.history()[0].limits.site_mode is ListMode.WHITE


def test_empty_white_sites_cannot_start_even_with_programs(session_factory):
    profiles = ProfileService(session_factory)
    profile = profiles.create(
        ProfileDraft("Пустой", 5, apps=(r"C:\Apps\app.exe",), site_mode=ListMode.WHITE)
    )
    with pytest.raises(ValidationError, match="разрешённый сайт"):
        SessionService(session_factory, MemoryBlocker()).preview(profile.id)


@pytest.mark.parametrize("end", ["stop", "tick", "recover"])
def test_windows_whitelist_no_admin_no_hosts_change_and_all_endings_clear(
    tmp_path, session_factory, end
):
    peer = BrowserPeer(tmp_path / "bridge")
    hosts = tmp_path / "hosts"
    original = b"# user hosts\r\n127.0.0.1 localhost"
    hosts.write_bytes(original)
    backend = WindowsBlocker(
        HostsBlocker(hosts, lambda: None), make_blocker(), lambda: False, browser=peer.blocker()
    )
    profile = ProfileService(session_factory).create(
        ProfileDraft("Учёба", 5, sites=("example.com",), site_mode=ListMode.WHITE)
    )
    clock = {"now": datetime(2026, 12, 6, 12, tzinfo=UTC)}
    sessions = SessionService(session_factory, backend, lambda: clock["now"])
    info = sessions.start(sessions.preview(profile.id))
    assert read_json(peer.client)["mode"] == "white"
    assert hosts.read_bytes() == original
    clock["now"] += timedelta(seconds=300 if end == "tick" else 60)
    result = sessions.stop(info.id) if end == "stop" else getattr(sessions, end)()
    assert result.end_reason in (EndReason.COMPLETED, EndReason.EARLY_SOFT, EndReason.RECOVERED)
    assert read_json(peer.client)["mode"] == "off"
    assert hosts.read_bytes() == original


def test_failed_browser_confirmation_compensates_without_recording_session(
    tmp_path, session_factory
):
    peer = BrowserPeer(tmp_path / "bridge")
    peer.reject = True
    hosts = tmp_path / "hosts"
    hosts.write_bytes(b"# user hosts")
    backend = WindowsBlocker(
        HostsBlocker(hosts, lambda: None), make_blocker(), lambda: False, browser=peer.blocker()
    )
    profile = ProfileService(session_factory).create(
        ProfileDraft("Учёба", 5, sites=("example.com",), site_mode=ListMode.WHITE)
    )
    sessions = SessionService(session_factory, backend)
    with pytest.raises(BlockerError):
        sessions.start(sessions.preview(profile.id))
    assert sessions.active() is None
    assert policy_message(peer.path / "policy.json", peer.now)["mode"] == "off"
    assert hosts.read_bytes() == b"# user hosts"


@pytest.mark.parametrize("mode", ["white", "black"])
def test_native_host_process_acknowledges_and_releases_expired_lease(tmp_path, mode):
    import os
    import threading
    import time

    directory = tmp_path / "NormDev" / "browser_bridge"
    revision = uuid4().hex
    write_json(
        directory / "policy.json",
        {
            "version": 1,
            "revision": revision,
            "mode": mode,
            "sites": ["example.com"],
            "expires": time.time() + 4,
        },
    )
    process = subprocess.Popen(
        [
            sys._base_executable,
            "-u",
            "-m",
            "app.focus.browser.host",
            f"chrome-extension://{'a' * 32}/",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, "LOCALAPPDATA": str(tmp_path), "PYTHONPATH": os.pathsep.join(sys.path)},
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    watchdog = threading.Timer(10, process.kill)
    watchdog.start()
    try:
        message = read_message(process.stdout)
        assert message is not None, process.stderr.read().decode("utf-8", errors="replace")
        assert message["mode"] == mode
        assert message["revision"] == revision
        send_message(process.stdin, {"type": "ack", "revision": revision, "mode": mode})
        deadline = time.monotonic() + 6
        acknowledged = False
        while time.monotonic() < deadline:
            message = read_message(process.stdout)
            assert message is not None, process.stderr.read().decode("utf-8", errors="replace")
            clients = list((directory / "clients").glob("*.json"))
            acknowledged |= any(read_json(p).get("revision") == revision for p in clients)
            if message["mode"] == "off":
                break
        assert message["mode"] == "off"
        assert acknowledged, [(str(p), p.read_text(encoding="utf-8")) for p in clients]
        process.stdin.close()
        assert process.wait(timeout=5) == 0
        assert list((directory / "clients").glob("*.json")) == []
    finally:
        watchdog.cancel()
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=5)
        process.stdout.close()
        process.stderr.close()


def test_editor_preview_and_active_session_distinguish_white_sites(qtbot, qapp, session_factory):
    from PySide6.QtWidgets import QDialog, QLabel

    from app.core.ui.theme import theme

    theme().install(qapp)
    profiles = ProfileService(session_factory)
    sessions = SessionService(session_factory, MemoryBlocker())
    section = FocusSection(profiles, sessions=sessions)
    qtbot.addWidget(section)
    section.resize(1000, 760)
    section.show()
    section.create_profile()
    section.editor.name.set_value("Учёба")
    section.editor.site_mode.buttons["white"].click()
    section.editor.site_input.set_value("https://www.Example.com/page")
    section.editor.save()
    profile = profiles.list()[0]
    assert profile.site_mode is ListMode.WHITE
    section.edit_profile(profile.id)
    assert section.editor.site_mode.value() == "white"
    assert section.editor.sites == ["example.com"]
    assert "расширение" in section.editor.sites_caption.text()
    section.editor.site_mode.buttons["black"].click()
    section.editor.cancel_button.click()
    assert profiles.get(profile.id).site_mode is ListMode.WHITE
    dialog = StartSessionDialog(section, sessions.preview(profile.id), sessions.now(), False)
    qtbot.addWidget(dialog)
    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert any("Разрешённые сайты (белый список)" in label for label in labels)
    assert any("Профили без расширения не контролируются" in label for label in labels)
    section.open_dialog = lambda d: QDialog.DialogCode.Accepted
    section.start_profile(profile.id)
    section.session_controller.timer.stop()
    assert "Белый список сайтов: 1" in section.active_view.rules_label.text()
    section.stop_session(sessions.active().id)
    assert "Белый список сайтов: 1" in section.history_view.table.rows()[0].toolTip()


def test_browser_clear_error_does_not_skip_hosts_cleanup(tmp_path):
    path = tmp_path / "hosts"
    original = b"# user hosts"
    path.write_bytes(original)
    hosts = HostsBlocker(path, lambda: None)
    hosts.apply(("example.com",))

    class BrokenBrowser:
        def clear(self):
            raise BlockerError("browser unavailable")

    backend = WindowsBlocker(hosts, make_blocker(), lambda: True, browser=BrokenBrowser())
    with pytest.raises(BlockerError):
        backend.clear()
    assert path.read_bytes() == original


def test_install_refuses_foreign_manifest_without_changing_launcher(tmp_path):
    manifest = tmp_path / "native-host.json"
    launcher = tmp_path / "native-host.cmd"
    manifest.write_text('{"name":"other.host"}', encoding="utf-8")
    launcher.write_text("original", encoding="utf-8")
    with pytest.raises(ValueError, match="чужой"):
        prepare_files("a" * 32, tmp_path, Path(sys.executable), Path.cwd())
    assert launcher.read_text(encoding="utf-8") == "original"
