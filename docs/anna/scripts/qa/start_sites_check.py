"""Прямой запуск согласованной проверки с UAC, без PowerShell."""

import ctypes
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
root = Path(__file__).resolve().parents[4]
python = root / ".venv/Scripts/pythonw.exe"
script = root / "docs/anna/scripts/qa/run_live_sites.py"
execute = ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteW
execute.argtypes = [
    wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
    wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int,
]
execute.restype = ctypes.c_void_p
print("Ожидается подтверждение Windows на запуск проверки…", flush=True)
result = execute(None, "runas", str(python), subprocess.list2cmdline([str(script)]), str(root), 1)
if not result or result <= 32:
    raise RuntimeError(f"Windows не запустила проверку: ShellExecute={result}, error={ctypes.get_last_error()}")
print("Windows приняла запрос запуска. Результат будет в docs/anna/drafts/qa/live.", flush=True)
