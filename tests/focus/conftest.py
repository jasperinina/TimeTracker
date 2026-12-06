import pytest

from app.focus.blocker import windows
from app.focus.blocker.browser import BrowserBlocker


@pytest.fixture(autouse=True)
def isolated_browser_bridge(tmp_path, monkeypatch):
    """Тесты WindowsBlocker не трогают связь с настоящими браузерами пользователя."""
    monkeypatch.setattr(windows, "BrowserBlocker", lambda: BrowserBlocker(tmp_path / "browser"))
