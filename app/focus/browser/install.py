"""Явная регистрация Native Messaging для текущего пользователя Windows.

Запуск: python -m app.focus.browser.install EXTENSION_ID
Никакие браузерные политики, DNS или прокси не изменяются.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from app.focus.browser.state import HOST_NAME, bridge_dir, write_json


def prepare_files(extension_id: str, directory: Path, executable: Path, project: Path) -> Path:
    if not re.fullmatch(r"[a-p]{32}", extension_id):
        raise ValueError("Укажите идентификатор расширения: 32 буквы от a до p")
    # cmd launcher сохраняет stdin/stdout Native Messaging. Пути не строятся из ввода сайтов.
    if any(ch in str(path) for path in (directory, executable, project) for ch in '\r\n"%'):
        raise ValueError("Путь установки содержит неподдерживаемые символы")
    manifest = directory / "native-host.json"
    # Разные ID Chrome/Edge допускаются. Повторный запуск добавляет origin, не стирая первый.
    origins = {f"chrome-extension://{extension_id}/"}
    if manifest.exists():
        previous = json.loads(manifest.read_text(encoding="utf-8"))
        if previous.get("name") != HOST_NAME:
            raise ValueError("Обнаружен чужой манифест Native Messaging, файл не изменён")
        origins.update(previous.get("allowed_origins", []))
    directory.mkdir(parents=True, exist_ok=True)
    launcher = directory / "native-host.cmd"
    launcher.write_text(
        "@echo off\r\nsetlocal DisableDelayedExpansion\r\nchcp 65001 >nul\r\n"
        f'cd /d "{project}"\r\nif errorlevel 1 exit /b 1\r\n'
        f'"{executable}" -u -m app.focus.browser.host %*\r\n',
        encoding="utf-8",
    )
    write_json(
        manifest,
        {
            "name": HOST_NAME,
            "description": "TimeTracker Focus browser connection",
            "path": str(launcher.resolve()),
            "type": "stdio",
            "allowed_origins": sorted(origins),
        },
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Связать расширение Chrome/Edge с TimeTracker")
    parser.add_argument("extension_id")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Этот установщик предназначен для Windows")
    import winreg

    directory = bridge_dir() / "host"
    manifest = directory / "native-host.json"
    keys = [
        rf"Software\{vendor}\NativeMessagingHosts\{HOST_NAME}"
        for vendor in (r"Google\Chrome", r"Microsoft\Edge")
    ]
    # Не перезаписывать регистрацию чужой установки без обсуждения.
    for path in keys:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                previous = winreg.QueryValueEx(key, "")[0]
            if Path(previous).resolve() != manifest.resolve():
                parser.error("Native Messaging уже зарегистрирован из другой папки")
        except FileNotFoundError:
            pass
    manifest = prepare_files(
        args.extension_id, directory, Path(sys.executable), Path(__file__).resolve().parents[3]
    )
    for path in keys:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest.resolve()))
    print("Связь зарегистрирована. Перезагрузите расширение в Chrome/Edge.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
