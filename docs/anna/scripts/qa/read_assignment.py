"""Только чтение исходного DOC; локальные копии для анализа задания."""

from pathlib import Path
import hashlib
import sys

import pythoncom
import win32com.client

sys.stdout.reconfigure(encoding="utf-8")
source = Path(r"C:\Users\jaspe\Downloads\Telegram Desktop\ИЗ, Григорьева Анна (26).doc")
out = Path(__file__).resolve().parents[2] / "drafts" / "qa" / "assignment"
out.mkdir(exist_ok=True)
before = hashlib.sha256(source.read_bytes()).hexdigest()
pythoncom.CoInitialize()
word = None
document = None
try:
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    word.AutomationSecurity = 3
    document = word.Documents.Open(
        FileName=str(source), ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False
    )
    (out / "assignment.txt").write_text(document.Content.Text, encoding="utf-8")
    word_out = Path(__file__).resolve().parents[2] / "drafts" / "qa" / "assignment"
    word_out.mkdir(parents=True, exist_ok=True)
    document.SaveAs2(str(word_out / "assignment.docx"), FileFormat=12, AddToRecentFiles=False)
    document.ExportAsFixedFormat(str(out / "assignment.pdf"), ExportFormat=17)
    print(document.Content.Text)
finally:
    if document is not None:
        document.Close(SaveChanges=0)
    if word is not None:
        word.Quit(SaveChanges=0)
    pythoncom.CoUninitialize()
    print("Original unchanged:", before == hashlib.sha256(source.read_bytes()).hexdigest())
