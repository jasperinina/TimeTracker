"""Сборка отчетов: схемы draw.io -> PNG, Markdown -> docx, затем Word
находит переносы таблиц (для подписей «Продолжение таблицы N»), обновляет оглавление
и сохраняет документ. PDF — только с флагом --pdf. Word: на macOS через AppleScript,
на Windows через COM (pywin32).

Запуск из папки docs/denis/report (отчет не должен быть открыт в Word):
    .venv/bin/python build.py                 # промежуточный отчет Закусилова Д.
    .venv/bin/python build.py final           # итоговый отчет Закусилова Д. по практике
    .venv/bin/python build.py anna            # промежуточный отчет Григорьевой А.
    .venv/bin/python build.py anna_final      # итоговый отчет Григорьевой А. по практике
    .venv/bin/python build.py --no-diagrams   # без перерисовки схем
    .venv/bin/python build.py --no-word       # без Word: переносы и оглавление не обновляются
    .venv/bin/python build.py --pdf           # дополнительно сохранить PDF рядом с docx
"""

import shutil
import subprocess
import sys
from pathlib import Path

import diagrams
import diagrams_anna
import md2docx
from md2docx import convert

DOCS = Path(__file__).resolve().parents[2]  # папка docs
REPORTS = {
    "denis": {
        "source": DOCS / "denis" / "report" / "report.md",
        "target": DOCS / "denis" / "ПрИ_401_Закусилов_Д_С_Промежуточный_отчет.docx",
        "student": "Закусилов",
        "title": md2docx.SUPERVISOR_NIKOLAEV,
        "diagrams": diagrams.ALL,
    },
    "final": {
        "source": DOCS / "denis" / "report" / "report_final.md",
        "target": DOCS / "denis" / "ПрИ_401_Закусилов_Д_С_Отчет_по_практике.docx",
        "student": "Закусилов",
        "title": md2docx.SUPERVISOR_MITYANINA,
        "diagrams": diagrams.ALL,
        "final": True,  # оформление по требованиям кафедры к итоговому отчету
    },
    "anna_final": {
        "source": DOCS / "anna" / "drafts" / "report" / "report_final.md",
        "target": DOCS / "anna" / "drafts" / "report" / "ПрИ-402_Григорьева_А_Д_Отчет_по_практике.docx",
        "student": "Григорьева",
        "title": md2docx.SUPERVISOR_MITYANINA,
        "diagrams": diagrams_anna.FINAL,
        "final": True,
    },
    "anna": {
        "source": DOCS / "anna" / "drafts" / "report" / "report.md",
        "target": DOCS / "anna" / "drafts" / "report" / "Григорьева_А_Д_Промежуточный_отчет.docx",
        "student": "Григорьева",
        "title": {},
        "diagrams": diagrams_anna.ALL,
    },
}
# Word из App Store работает в песочнице и свободно открывает файлы только в своем контейнере
WORD_DIR = Path.home() / "Library/Containers/com.microsoft.Word/Data"
TITLE_TABLES = 1  # таблицы титульного листа перед таблицами отчета

PAGES_SCRIPT = """
with timeout of 300 seconds
tell application "Microsoft Word"
  open POSIX file "{path}"
  set d to document "{name}"
  repaginate d
  set out to ""
  repeat with k from 1 to count of tables of d
    set t to table k of d
    set rowline to ""
    repeat with i from 1 to count of rows of t
      set pg to get range information (text object of (row i of t)) ¬
        information type active end page number
      set rowline to rowline & pg & ","
    end repeat
    set out to out & rowline & linefeed
  end repeat
  close d saving no
  return out
end tell
end timeout
"""

FINAL_SCRIPT = """
with timeout of 300 seconds
tell application "Microsoft Word"
  open POSIX file "{path}"
  set d to document "{name}"
  repaginate d
  update (table of contents 1 of d)
  repaginate d
  update (table of contents 1 of d)
  save d
{export}  close d saving no
end tell
end timeout
"""


WIN = sys.platform == "win32"
WD_ACTIVE_END_PAGE = 3  # WdInformation.wdActiveEndPageNumber
WD_EXPORT_PDF = 17  # WdExportFormat.wdExportFormatPDF


def win_word():
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    return word


def win_row_pages(docx: Path) -> list[list[int]]:
    word = win_word()
    try:
        d = word.Documents.Open(str(docx.resolve()), False, True)
        d.Repaginate()
        out = []
        for t in d.Tables:
            out.append([int(r.Range.Information(WD_ACTIVE_END_PAGE)) for r in t.Rows])
        d.Close(0)
        return out
    finally:
        word.Quit()


def win_finalize(docx: Path, with_pdf: bool) -> Path:
    word = win_word()
    try:
        d = word.Documents.Open(str(docx.resolve()))
        for _ in range(2):
            d.Repaginate()
            if d.TablesOfContents.Count:
                d.TablesOfContents(1).Update()
        d.Save()
        if with_pdf:
            d.ExportAsFixedFormat(str(docx.with_suffix(".pdf").resolve()), WD_EXPORT_PDF)
        d.Close(0)
    finally:
        word.Quit()
    return docx.with_suffix(".pdf") if with_pdf else docx


def word_copy(docx: Path) -> Path:
    work = WORD_DIR / "tt_report.docx"
    shutil.copy(docx, work)
    return work


def row_pages(docx: Path) -> list[list[int]]:
    if WIN:
        return win_row_pages(docx)
    work = word_copy(docx)
    out = subprocess.run(
        ["osascript", "-e", PAGES_SCRIPT.format(path=work, name=work.name)],
        check=True, capture_output=True, text=True,
    ).stdout
    work.unlink()
    return [[int(p) for p in line.strip(",").split(",") if p] for line in out.split("\n")
            if line.strip()]


def find_breaks(docx: Path, parts, breaks: dict) -> bool:
    """Добавляет в breaks строку, с которой таблица переходит на новую страницу.
    Таблицы обрабатываются по порядку: разрыв в одной таблице сдвигает все следующие,
    поэтому их прежние разрывы сбрасываются и находятся заново на следующем проходе."""
    pages = row_pages(docx)[TITLE_TABLES:]
    for (number, start), rows in zip(parts, pages):
        for j in range(1, len(rows)):  # rows[0] — заголовок части
            if rows[j] > rows[j - 1]:
                logical = start + j - 1
                if logical in breaks.setdefault(number, set()):
                    break
                breaks[number].add(logical)
                for later in [k for k in breaks if k > number]:
                    del breaks[later]
                return True
    return False


def finalize_in_word(docx: Path, with_pdf: bool = False) -> Path:
    if WIN:
        return win_finalize(docx, with_pdf)
    work = word_copy(docx)
    pdf = WORD_DIR / "tt_report.pdf"
    export = f'  save as d file name "{pdf}" file format format PDF\n' if with_pdf else ""
    subprocess.run(
        ["osascript", "-e", FINAL_SCRIPT.format(path=work, name=work.name, export=export)],
        check=True,
    )
    shutil.move(str(work), docx)
    if not with_pdf:
        return docx
    target_pdf = docx.with_suffix(".pdf")
    shutil.move(str(pdf), target_pdf)
    return target_pdf


if __name__ == "__main__":
    name = next((a for a in sys.argv[1:] if a in REPORTS), "denis")
    report = REPORTS[name]
    SOURCE, TARGET = report["source"], report["target"]
    md2docx.STUDENT = report["student"]
    md2docx.FINAL = report.get("final", False)
    md2docx.TITLE_PARAGRAPHS.update(report["title"])
    if "--no-diagrams" not in sys.argv:
        for fn in report["diagrams"]:
            print(fn())
    breaks: dict[int, set[int]] = {}
    parts = convert(SOURCE, TARGET, breaks)
    if "--no-word" not in sys.argv:
        for _ in range(60):
            if not find_breaks(TARGET, parts, breaks):
                break
            parts = convert(SOURCE, TARGET, breaks)
        print("переносы таблиц:", {k: sorted(v) for k, v in breaks.items() if v})
        print(finalize_in_word(TARGET, with_pdf="--pdf" in sys.argv))
    print(TARGET)
