"""Составной блокировщик Windows. Подключается явно, не включается при импорте."""

from collections.abc import Callable

from app.focus.blocker.base import Limits
from app.focus.blocker.browser import BrowserBlocker
from app.focus.blocker.hosts import HostsBlocker, is_admin, system_hosts_path
from app.focus.blocker.processes import ProcessBlocker
from app.focus.domain.errors import BlockerError
from app.focus.domain.models import ListMode
from app.focus.domain.rules import normalize_domain


class WindowsBlocker:
    simulated = False

    def __init__(
        self,
        hosts: HostsBlocker | None = None,
        processes: ProcessBlocker | None = None,
        admin_check: Callable[[], bool] = is_admin,
        browser: BrowserBlocker | None = None,
    ) -> None:
        self.hosts = hosts if hosts is not None else HostsBlocker(system_hosts_path())
        self.processes = processes if processes is not None else ProcessBlocker()
        self._admin_check = admin_check
        self.browser = browser if browser is not None else BrowserBlocker()
        self._black_sites: tuple[str, ...] = ()
        self._browser_black_active = False

    @property
    def warnings(self) -> tuple[str, ...]:
        issues = tuple(issue.message for issue in self.processes.last_scan.issues)
        if self._black_sites and not self._browser_black_active:
            issues += (
                "Расширение браузера не подключено. Работает только hosts: "
                "уже открытые соединения и другой способ разрешения адресов могут "
                "сохранять доступ к сайтам. Подключите TimeTracker Focus в Chrome/Edge.",
            )
        return issues

    def apply(self, limits: Limits) -> None:
        try:
            site_mode = ListMode(limits.site_mode)
        except (ValueError, TypeError) as exc:
            raise BlockerError("Неизвестный режим списка сайтов") from exc
        sites = tuple(normalize_domain(value) for value in limits.sites)
        apps = self.processes.validate(limits.apps, mode=limits.app_mode)
        white_sites = site_mode is ListMode.WHITE
        use_browser = white_sites or bool(sites and self.browser.connected())
        if use_browser:
            sites = self.browser.validate(sites)
        if sites and not white_sites and not self._admin_check():
            raise BlockerError(
                "Для блокировки сайтов запустите TimeTracker от имени администратора"
            )
        self.processes.clear()
        if not use_browser:
            self.browser.clear()
        self.hosts.apply(() if white_sites else sites)
        self._black_sites = () if white_sites else sites
        self._browser_black_active = False
        if use_browser:
            self.browser.apply(sites, mode=site_mode)
            self._browser_black_active = not white_sites
        self.processes.apply(apps, mode=limits.app_mode)
        result = self.processes.poll()
        if result.issues:
            raise BlockerError(result.issues[0].message)

    def poll(self) -> None:
        # Браузер мог открыться уже после запуска профиля через hosts.
        if self._black_sites and not self._browser_black_active and self.browser.connected():
            self.browser.apply(self._black_sites, mode=ListMode.BLACK)
            self._browser_black_active = True
        self.browser.poll()
        self.processes.poll()

    def clear(self) -> None:
        # Отключаем контроль программ сразу, даже если hosts временно недоступен.
        self.processes.clear()
        self._black_sites = ()
        self._browser_black_active = False
        # Попытаться снять обе части даже при ошибке одной из них.
        try:
            self.browser.clear()
        finally:
            self.hosts.clear()
