"""Короткоживущие правила и подтверждения расширения. Сайты посещений не собираются."""

import json
import os
import re
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from app.core.db import APP_DIR_NAME

HOST_NAME = "com.timetracker.focus"
LEASE_SECONDS = 8.0
CLIENT_SECONDS = 5.0
MAX_DOMAINS = 1000
TOKEN = re.compile(r"[a-f0-9]{32}")


def bridge_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / APP_DIR_NAME / "browser_bridge"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            json.dump(value, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        # Windows: короткое чтение другим процессом может временно запретить rename.
        # Повторяем атомарную замену, не перезаписываем живой JSON через truncate.
        for attempt in range(10):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.02)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def read_json(path: Path) -> dict:
    try:
        if path.stat().st_size > 1_000_000:
            return {}
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def policy_message(path: Path, now: float) -> dict:
    """Повреждённые или просроченные данные всегда означают снятие мягких ограничений."""
    value = read_json(path)
    revision = value.get("revision", "")
    if not isinstance(revision, str) or not TOKEN.fullmatch(revision):
        revision = ""
    domains = value.get("sites")
    deadline = value.get("expires")
    valid = (
        value.get("version") == 1
        and value.get("mode") in ("white", "black")
        and revision
        and isinstance(deadline, (float, int))
        and now < deadline <= now + LEASE_SECONDS + 1
        and isinstance(domains, list)
        and 0 < len(domains) <= MAX_DOMAINS
        and all(
            isinstance(domain, str)
            and len(domain) <= 253
            and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", domain)
            for domain in domains
        )
    )
    return {
        "type": "policy",
        "revision": revision,
        "mode": value["mode"] if valid else "off",
        "sites": domains if valid else [],
        "expires": deadline if valid else 0,
    }
