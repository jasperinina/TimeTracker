"""Запрос UAC либо скрытый запуск серии; PowerShell не используется."""

import ctypes
import runpy
import subprocess
import sys
import traceback
from ctypes import wintypes
from pathlib import Path

root = Path(__file__).resolve().parents[4]
out = root / "docs/anna/drafts/qa/measurements-20261207"
out.mkdir(parents=True, exist_ok=True)
if "--worker" in sys.argv:
    with (out / "admin-series.log").open("w", encoding="utf-8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        sys.argv = [str(Path(__file__).with_name("practice_measurements.py")), "black"]
        try:
            runpy.run_path(sys.argv[0], run_name="__main__")
        except BaseException:
            traceback.print_exc(file=log)
            raise
else:
    execute = ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteW
    execute.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
                       wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int]
    execute.restype = ctypes.c_void_p
    print("Waiting for Windows administrator approval", flush=True)
    result = execute(None, "runas", str(root / ".venv/Scripts/pythonw.exe"),
                     subprocess.list2cmdline([str(Path(__file__).resolve()), "--worker"]),
                     str(root), 1)
    if not result or result <= 32:
        raise RuntimeError(f"Windows did not start the series: code={result}, error={ctypes.get_last_error()}")
    print("Windows accepted the launch request", flush=True)
