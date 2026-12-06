"""Преобразование черновиков Markdown в .docx с оформлением для учебных отчетов.

Использование: python md2docx.py input.md [output.docx]
Поддерживается: заголовки #/##/###, абзацы, списки "- " и "1. ", цитаты "> ",
таблицы, **жирный** и `код` внутри строки, ссылки [текст](адрес) -> текст.
"""

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.image.image import Image as DocxImage
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Times New Roman"
BODY_PT = 14
TABLE_PT = 11
WIDE_TABLE_PT = 9
TEXT_WIDTH_CM = 21 - 3 - 1.5

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")
LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def set_font(run_or_style, size=None, bold=None, italic=None):
    font = run_or_style.font
    font.name = FONT
    font.color.rgb = RGBColor(0, 0, 0)
    if size:
        font.size = Pt(size)
    if bold is not None:
        font.bold = bold
    if italic is not None:
        font.italic = italic
    rpr = run_or_style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT)


def setup_document():
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = Cm(3)
    section.right_margin = Cm(1.5)
    section.top_margin = section.bottom_margin = Cm(2)

    normal = doc.styles["Normal"]
    set_font(normal, BODY_PT)
    pf = normal.paragraph_format
    pf.line_spacing = 1.5
    pf.first_line_indent = Cm(1.25)
    pf.space_before = pf.space_after = Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for level, size in ((1, 16), (2, 14), (3, 14)):
        style = doc.styles[f"Heading {level}"]
        set_font(style, size, bold=True, italic=False)
        hpf = style.paragraph_format
        hpf.first_line_indent = Cm(1.25) if level > 1 else Cm(0)
        hpf.alignment = WD_ALIGN_PARAGRAPH.CENTER if level == 1 else WD_ALIGN_PARAGRAPH.LEFT
        hpf.space_before = Pt(12)
        hpf.space_after = Pt(6)
        hpf.keep_with_next = True
    return doc


def add_inline(paragraph, text, size=None, bold=False, italic=False):
    text = LINK.sub(r"\1", text)
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            set_font(run, size, bold=True, italic=italic)
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            set_font(run, size, bold=bold, italic=italic)
            run.font.name = "Consolas"
            run.element.rPr.rFonts.set(qn("w:ascii"), "Consolas")
            run.element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
        else:
            run = paragraph.add_run(part)
            set_font(run, size, bold=bold, italic=italic)


def shade(cell, color):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcpr.append(shd)


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def add_table(doc, rows):
    header, body = rows[0], rows[1:]
    cols = len(header)
    size = WIDE_TABLE_PT if cols > 6 else TABLE_PT
    table = doc.add_table(rows=0, cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    # ширина колонок пропорциональна объему текста, в сумме — ширина полосы набора
    def text_len(cells, c):
        return len(LINK.sub(r"\1", cells[c]).replace("**", "").replace("`", "")) if c < len(cells) else 0

    weights = []
    for c in range(cols):
        longest = max(text_len(cells, c) for cells in rows)
        weights.append(min(max(longest, 8), 70) ** 0.75)
    total_cm = TEXT_WIDTH_CM
    widths = [Cm(total_cm * w / sum(weights)) for w in weights]
    for r, cells in enumerate([header, *body]):
        row = table.add_row()
        tr_pr = row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
        if r == 0:
            header_flag = OxmlElement("w:tblHeader")
            tr_pr.append(header_flag)
        for c in range(cols):
            text = cells[c] if c < len(cells) else ""
            cell = row.cells[c]
            cell.width = widths[c]
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER if r == 0 or len(text) <= 3 else WD_ALIGN_PARAGRAPH.LEFT
            )
            add_inline(p, text, size=size, bold=(r == 0))
            if r == 0:
                shade(cell, "D9D9D9")
    for c, col in enumerate(table.columns):
        col.width = widths[c]
    spacer = doc.add_paragraph()
    spacer.paragraph_format.line_spacing = 1.0


def add_list_item(doc, marker, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(1.25 + 0.75)
    pf.first_line_indent = Cm(-0.75)
    add_inline(p, f"{marker}\t" if marker else "")
    add_inline(p, text)
    pf.tab_stops.add_tab_stop(Cm(1.25 + 0.75))


def caption(doc, text, center):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    pf.keep_with_next = not center
    pf.space_after = Pt(6) if center else Pt(0)
    add_inline(p, text)


def add_figure(doc, src_dir, path, text, number):
    image = (src_dir / path).resolve()
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.keep_with_next = True
    pf.space_before = Pt(6)
    info = DocxImage.from_file(str(image))
    w, h = info.px_width, info.px_height
    width = min(TEXT_WIDTH_CM, w / 96 * 2.54)
    max_height = 21.0
    if width * h / w > max_height:
        width = max_height * w / h
    p.add_run().add_picture(str(image), width=Cm(width))
    caption(doc, f"Рисунок {number} – {text}", center=True)


def add_code(doc, code_lines):
    for code in code_lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0.5)
        pf.line_spacing = 1.0
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(code or " ")
        set_font(run, 10)
        run.font.name = "Consolas"
        run.element.rPr.rFonts.set(qn("w:ascii"), "Consolas")
        run.element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
    doc.add_paragraph().paragraph_format.line_spacing = 1.0


def convert(src: Path, dst: Path):
    doc = setup_document()
    lines = src.read_text(encoding="utf-8").splitlines()
    para: list[str] = []
    figures = tables = 0
    i = 0

    def flush():
        if para:
            add_inline(doc.add_paragraph(), " ".join(para))
            para.clear()

    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()

        if not stripped:
            flush()
        elif m := re.match(r"^!\[(.*)\]\((.*)\)$", stripped):
            flush()
            figures += 1
            add_figure(doc, src.parent, m.group(2), m.group(1), figures)
        elif m := re.match(r"^Таблица:\s*(.*)", stripped):
            flush()
            tables += 1
            caption(doc, f"Таблица {tables} – {m.group(1)}", center=False)
        elif stripped.startswith("```"):
            flush()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i].rstrip())
                i += 1
            add_code(doc, code)
        elif m := re.match(r"^(#{1,3})\s+(.*)", stripped):
            flush()
            h = doc.add_heading(level=len(m.group(1)))
            add_inline(h, m.group(2), bold=True)
        elif stripped.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = split_row(lines[i])
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue
        elif stripped.startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip())
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(1.25)
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            add_inline(p, " ".join(quote), size=12, italic=True)
            continue
        elif m := re.match(r"^(-|\d+\.) (.*)", stripped):
            flush()
            text = m.group(2)
            # продолжение пункта на следующих строках с отступом
            while i + 1 < len(lines) and lines[i + 1].startswith("  ") and lines[i + 1].strip():
                i += 1
                text += " " + lines[i].strip()
            add_list_item(doc, "–" if m.group(1) == "-" else m.group(1), text)
        elif line.startswith("   ") and doc.paragraphs and not para:
            add_inline(doc.paragraphs[-1], " " + stripped)
        else:
            para.append(stripped)
        i += 1
    flush()
    doc.save(dst)


if __name__ == "__main__":
    source = Path(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else source.with_suffix(".docx")
    convert(source, target)
    print(target)
