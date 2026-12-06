"""Запуск согласованной проверки без консольного окна, с локальным журналом."""

import runpy
import sys
import traceback
from pathlib import Path

folder = Path(__file__).resolve().parent
script = folder / "live_focus_check.py"
sys.argv = [str(script), "--system-sites"]
with (folder.parents[1] / "drafts" / "qa" / "live-sites-launch.log").open("w", encoding="utf-8", buffering=1) as log:
    sys.stdout = log
    sys.stderr = log
    try:
        runpy.run_path(str(script), run_name="__main__")
    except BaseException:
        traceback.print_exc(file=log)
        raise
