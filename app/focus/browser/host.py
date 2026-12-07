"""Native Messaging stdio host. Вызывается браузером, не запускает ограничения сам."""

import json
import os
import re
import struct
import sys
import threading
import time
from uuid import uuid4

from app.focus.browser.state import bridge_dir, policy_message, write_json


def read_message(stream) -> dict | None:
    def exact(size):
        chunks = bytearray()
        while len(chunks) < size:
            chunk = stream.read(size - len(chunks))
            if not chunk:
                break
            chunks.extend(chunk)
        return bytes(chunks)

    header = exact(4)
    if not header:
        return None
    if len(header) != 4:
        raise ValueError("Incomplete native message")
    size = struct.unpack("=I", header)[0]
    if not 0 < size <= 64_000:
        raise ValueError("Invalid native message size")
    data = exact(size)
    if len(data) != size:
        raise ValueError("Incomplete native message body")
    value = json.loads(data.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Invalid native message")
    return value


def send_message(stream, value: dict) -> None:
    data = json.dumps(value, ensure_ascii=False).encode("utf-8")
    stream.write(struct.pack("=I", len(data)))
    stream.write(data)
    stream.flush()


def main() -> int:
    # Origin проверяет браузер по allowed_origins манифеста; здесь ещё проверяем форму.
    if len(sys.argv) < 2 or not re.fullmatch(r"chrome-extension://[a-p]{32}/", sys.argv[1]):
        return 1
    if os.name == "nt":
        import msvcrt

        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    directory = bridge_dir()
    client_file = directory / "clients" / f"{uuid4().hex}.json"
    lock = threading.Lock()
    stopped = threading.Event()
    acknowledged = {"revision": "", "mode": "off", "error": ""}

    def publish() -> None:
        try:
            while not stopped.is_set():
                message = policy_message(directory / "policy.json", time.time())
                send_message(sys.stdout.buffer, message)
                with lock:
                    state = dict(acknowledged)
                write_json(client_file, {**state, "seen": time.time()})
                stopped.wait(0.5)
        except (OSError, ValueError) as exc:
            print(f"TimeTracker native bridge: {exc}", file=sys.stderr, flush=True)
            stopped.set()
            # Основной поток может ждать stdin. Закрываем только собственный host:
            # браузер получит disconnect и снимет правила, а не зависнет на старом ACK.
            try:
                client_file.unlink(missing_ok=True)
            except OSError:
                pass
            os._exit(1)

    writer = threading.Thread(target=publish, daemon=True)
    writer.start()
    try:
        while not stopped.is_set():
            message = read_message(sys.stdin.buffer)
            if message is None:
                break
            if message.get("type") != "ack":
                continue
            revision = message.get("revision", "")
            if not isinstance(revision, str) or len(revision) > 32:
                continue
            with lock:
                acknowledged.update(
                    revision=revision,
                    mode=message["mode"] if message.get("mode") in ("white", "black") else "off",
                    error=str(message.get("error", ""))[:300],
                )
    except (OSError, ValueError):
        return 1
    finally:
        stopped.set()
        writer.join(timeout=2)
        try:
            client_file.unlink(missing_ok=True)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
