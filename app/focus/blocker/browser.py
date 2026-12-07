"""Списки сайтов в подключённых профилях Chrome/Edge, с подтверждением правил."""

import time
from collections.abc import Callable, Sequence
from pathlib import Path
from uuid import uuid4

from app.focus.browser.state import (
    CLIENT_SECONDS,
    LEASE_SECONDS,
    MAX_DOMAINS,
    TOKEN,
    bridge_dir,
    read_json,
    write_json,
)
from app.focus.domain.errors import BlockerError
from app.focus.domain.models import ListMode
from app.focus.domain.rules import normalize_domain


class BrowserBlocker:
    def __init__(
        self,
        directory: Path | None = None,
        *,
        now: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 3.0,
    ) -> None:
        self.directory = directory if directory is not None else bridge_dir()
        self._now = now
        self._sleep = sleep
        self._timeout = timeout
        self._sites: tuple[str, ...] = ()
        self._revision = ""
        self._mode = ListMode.WHITE

    def connected(self) -> bool:
        return bool(self._clients())

    def _clients(self) -> dict[str, dict]:
        result = {}
        try:
            paths = list((self.directory / "clients").glob("*.json"))
        except OSError as exc:
            raise BlockerError("Не удалось проверить подключение расширения") from exc
        for path in paths:
            if not TOKEN.fullmatch(path.stem):
                continue
            value = read_json(path)
            seen = value.get("seen")
            if isinstance(seen, (float, int)) and 0 <= self._now() - seen <= CLIENT_SECONDS:
                result[path.stem] = value
        return result

    def validate(self, sites: Sequence[str]) -> tuple[str, ...]:
        clean = tuple(dict.fromkeys(normalize_domain(site) for site in sites))
        if not clean or len(clean) > MAX_DOMAINS:
            raise BlockerError(f"Для расширения укажите от 1 до {MAX_DOMAINS} доменов")
        if not self._clients():
            raise BlockerError(
                "Подключите расширение TimeTracker Focus в Chrome или Edge и откройте браузер. "
                "Без подключённого расширения браузерные правила недоступны."
            )
        return clean

    def _publish(self, mode: str) -> None:
        try:
            write_json(
                self.directory / "policy.json",
                {
                    "version": 1,
                    "revision": self._revision,
                    "mode": mode,
                    "sites": list(self._sites) if mode != "off" else [],
                    "expires": self._now() + LEASE_SECONDS if mode != "off" else 0,
                },
            )
        except OSError as exc:
            raise BlockerError("Не удалось передать правила расширению браузера") from exc

    def _wait(self, targets: set[str], mode: str) -> None:
        deadline = time.monotonic() + self._timeout
        while True:
            clients = self._clients()
            if all(
                key in clients
                and clients[key].get("revision") == self._revision
                and clients[key].get("mode") == mode
                and not clients[key].get("error")
                for key in targets
            ):
                return
            if time.monotonic() >= deadline:
                raise BlockerError("Расширение браузера не подтвердило изменение правил. Повторите")
            self._sleep(0.05)

    def apply(self, sites: Sequence[str], *, mode: ListMode = ListMode.WHITE) -> None:
        try:
            selected = ListMode(mode)
        except (ValueError, TypeError) as exc:
            raise BlockerError("Неизвестный режим списка сайтов") from exc
        self._sites = self.validate(sites)
        self._mode = selected
        targets = set(self._clients())
        if not targets:
            raise BlockerError("Связь с расширением браузера потеряна")
        self._revision = uuid4().hex
        self._publish(self._mode.value)
        self._wait(targets, self._mode.value)

    def poll(self) -> None:
        if not self._sites:
            return
        clients = self._clients()
        if not clients:
            raise BlockerError("Связь с расширением потеряна. Повторите")
        self._publish(self._mode.value)
        if any(
            value.get("revision") != self._revision
            or value.get("mode") != self._mode.value
            or value.get("error")
            for value in clients.values()
        ):
            self._wait(set(clients), self._mode.value)

    def clear(self) -> None:
        if not self._sites and not (self.directory / "policy.json").exists():
            return
        self._sites = ()
        self._revision = uuid4().hex
        targets = set(self._clients())
        self._publish("off")
        self._wait(targets, "off")
