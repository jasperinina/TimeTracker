"""Только чтение: инструменты и браузеры для выбора механизма белого списка сайтов."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import winreg

sys.stdout.reconfigure(encoding="utf-8")
result = {
    "python": sys.version.split()[0],
    "node": shutil.which("node"),
    "cryptography": importlib.util.find_spec("cryptography") is not None,
    "websocket": importlib.util.find_spec("websocket") is not None,
    "browsers": {},
}
for name, executable, suffix in (
    ("chrome", "chrome.exe", "Google/Chrome/Application/chrome.exe"),
    ("edge", "msedge.exe", "Microsoft/Edge/Application/msedge.exe"),
):
    candidates = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            key_path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{executable}"
            with winreg.OpenKey(hive, key_path) as key:
                candidates.append(winreg.QueryValueEx(key, "")[0])
        except OSError:
            pass
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(variable):
            candidates.append(str(Path(os.environ[variable]) / suffix))
    result["browsers"][name] = [str(p) for c in dict.fromkeys(candidates) if (p := Path(c)).is_file()]
print(json.dumps(result, ensure_ascii=False, indent=2))
