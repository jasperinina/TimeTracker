"""Преобразование черновиков Markdown в .docx с оформлением для учебных отчетов.

Использование: python md2docx.py input.md [output.docx]
Копия скрипта Григорьевой А. с дополнениями для отчета Закусилова Д.: титульный лист,
оглавление (поле Word), новая страница перед разделом первого уровня, подсветка
заметок вида **[Дополнить ...]**.
Поддерживается: заголовки #/##/###, абзацы, списки "- " и "1. ", цитаты "> ",
таблицы, **жирный** и `код` внутри строки, ссылки [текст](адрес) -> текст.
"""

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.image.image import Image as DocxImage
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Times New Roman"
BODY_PT = 14
TABLE_PT = 11
WIDE_TABLE_PT = 10  # не меньше 10 пт по требованиям кафедры
TEXT_WIDTH_CM = 21 - 3 - 1
LINE_PT = 21  # одна строка основного текста (14 пт × 1,5)

# Оформление итогового отчета по требованиям кафедры (правила оформления и презентация
# «Оформление отчета по практике»): заголовки не жирные, между текстом и следующим
# заголовком две пустые строки, перечисления и список литературы с красной строки,
# содержание с третьим уровнем и приложениями. build.py включает для цели final;
# промежуточные отчеты собираются по-прежнему.
FINAL = False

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
    section.right_margin = Cm(1)
    section.top_margin = section.bottom_margin = Cm(2)

    normal = doc.styles["Normal"]
    set_font(normal, BODY_PT)
    pf = normal.paragraph_format
    pf.line_spacing = 1.5
    pf.first_line_indent = Cm(1.25)
    pf.space_before = pf.space_after = Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for level, size in ((1, 14), (2, 14), (3, 14)):
        style = doc.styles[f"Heading {level}"]
        set_font(style, size, bold=not FINAL, italic=False)
        hpf = style.paragraph_format
        hpf.first_line_indent = Cm(1.25) if level > 1 else Cm(0)
        hpf.alignment = WD_ALIGN_PARAGRAPH.CENTER if level == 1 else WD_ALIGN_PARAGRAPH.LEFT
        # между заголовком главы, параграфа и текстом – одна пустая строка;
        # в итоговом отчете между текстом и следующим заголовком – две
        hpf.space_before = Pt(0 if level == 1 else LINE_PT * (2 if FINAL else 1))
        hpf.space_after = Pt(LINE_PT)
        hpf.line_spacing = 1.5 if FINAL else 1.0
        hpf.keep_with_next = True
    if FINAL:
        section.footer_distance = Cm(1.25)
        # строки содержания: 14 пт, не жирные, без отступов, как в образце кафедры
        from docx.enum.style import WD_STYLE_TYPE

        for level in (1, 2, 3):
            style = doc.styles.add_style(f"toc {level}", WD_STYLE_TYPE.PARAGRAPH)
            style.element.set(qn("w:styleId"), f"TOC{level}")
            style.element.attrib.pop(qn("w:customStyle"), None)
            style.base_style = normal
            set_font(style, BODY_PT, bold=False)
            tpf = style.paragraph_format
            tpf.first_line_indent = Cm(0)
            tpf.left_indent = Cm(0)
            tpf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            tpf.line_spacing = 1.3  # интервал содержания правилами не задан; так оно на одной странице
    return doc


def add_inline(paragraph, text, size=None, bold=False, italic=False):
    text = LINK.sub(r"\1", text)
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            set_font(run, size, bold=True, italic=italic)
            if part[2:3] == "[":
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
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


def add_table(doc, rows, number=0, breaks=()):
    """Таблица; breaks — номера строк (заголовок = 0), с которых начинается новая страница.
    На каждом разрыве таблица делится: перед продолжением ставится «Продолжение таблицы N»
    и повторяется строка заголовка. Возвращает номера первых строк данных каждой части."""
    header, body = rows[0], rows[1:]
    cols = len(header)
    size = WIDE_TABLE_PT if cols > 6 else TABLE_PT

    # ширина колонок пропорциональна объему текста, в сумме – ширина полосы набора
    def text_len(cells, c):
        return len(LINK.sub(r"\1", cells[c]).replace("**", "").replace("`", "")) if c < len(cells) else 0

    # в широкой таблице итогового отчета заголовки столбцов (кроме первого) повернуты
    vertical = FINAL and cols > 6
    weights = []
    for c in range(cols):
        source = body if vertical and c else rows
        longest = max(text_len(cells, c) for cells in source)
        weights.append(min(max(longest, 3 if vertical and c else 13), 70) ** 0.75)
    cm = [TEXT_WIDTH_CM * w / sum(weights) for w in weights]
    if FINAL:
        # столбец не уже самого длинного слова: иначе Word разрывает слово посередине
        def word_cm(c):
            source = body if vertical and c else rows
            words = [w for cells in source if c < len(cells)
                     for w in LINK.sub(r"", cells[c]).replace("**", "").split()]
            longest = max((len(w) for w in words), default=1)
            # заголовок набран полужирным: его слова шире
            bold = max((len(w) for w in LINK.sub(r"", header[c] if c < len(header) else "")
                        .split()), default=1) if not (vertical and c) else 1
            return max(longest * 0.19, bold * 0.215) * size / 11 + 0.45
        need = [word_cm(c) for c in range(cols)]
        for _ in range(cols):
            short = [c for c in range(cols) if cm[c] < need[c] - 1e-6]
            if not short:
                break
            for c in short:
                cm[c] = need[c]
            free = [c for c in range(cols) if c not in short and cm[c] > need[c]]
            excess = sum(cm) - TEXT_WIDTH_CM
            spare = sum(cm[c] - need[c] for c in free)
            for c in free:
                cm[c] -= excess * (cm[c] - need[c]) / spare if spare else 0
    widths = [Cm(w) for w in cm]

    def make_part(part_rows):
        table = doc.add_table(rows=0, cols=cols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for r, cells in enumerate([header, *part_rows]):
            row = table.add_row()
            tr_pr = row._tr.get_or_add_trPr()
            tr_pr.append(OxmlElement("w:cantSplit"))
            if r == 0:
                tr_pr.append(OxmlElement("w:tblHeader"))
                if vertical:
                    height = OxmlElement("w:trHeight")
                    height.set(qn("w:val"), str(int(3.2 / 2.54 * 1440)))
                    height.set(qn("w:hRule"), "atLeast")
                    tr_pr.append(height)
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
                if vertical and r == 0 and c:
                    tc_pr = cell._tc.get_or_add_tcPr()
                    direction = OxmlElement("w:textDirection")
                    direction.set(qn("w:val"), "btLr")
                    tc_pr.append(direction)
                    valign = OxmlElement("w:vAlign")
                    valign.set(qn("w:val"), "center")
                    tc_pr.append(valign)
        for c, col in enumerate(table.columns):
            col.width = widths[c]

    # перенос после заголовка или первой строки: таблица целиком начинается с новой
    # страницы, иначе внизу страницы осталась бы одна подпись с шапкой
    if FINAL and any(b <= 2 for b in breaks) and doc.paragraphs:
        doc.paragraphs[-1].paragraph_format.page_break_before = True
    cuts = [b for b in sorted(set(breaks)) if 2 < b <= len(body)]
    starts = [1, *cuts]
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else len(body) + 1
        if i:
            p = doc.add_paragraph()
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.page_break_before = True
            add_inline(p, f"Продолжение таблицы {number}")
        make_part(body[s - 1:e - 1])
    spacer = doc.add_paragraph()
    # после таблицы – одна пустая строка основного текста
    spacer.paragraph_format.line_spacing = 1.5 if FINAL else 1.0
    return starts


def add_list_item(doc, marker, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    if FINAL:
        # маркер с красной строки 1,25, следующие строки – от левого поля
        add_inline(p, f"{marker} " if marker else "")
        add_inline(p, text)
        return
    pf.left_indent = Cm(1.25 + 0.75)
    pf.first_line_indent = Cm(-0.75)
    add_inline(p, f"{marker}\t" if marker else "")
    add_inline(p, text)
    pf.tab_stops.add_tab_stop(Cm(1.25 + 0.75))


def caption(doc, text, center, space_before=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    pf.keep_with_next = not center
    pf.line_spacing = 1.0
    # до и после рисунка – одна пустая строка; подпись таблицы стоит вплотную к ней,
    # а от предыдущего текста отделяется пустой строкой (итоговый отчет)
    pf.space_after = Pt(LINE_PT) if center else Pt(0)
    if space_before:
        pf.space_before = Pt(LINE_PT)
    add_inline(p, text)


def add_tc(paragraph, text, level=1):
    """Скрытый элемент содержания (поле TC): попадает в TOC с ключом \\f."""
    run = paragraph.add_run()
    for tag, instr in (("begin", None), (None, f'TC "{text}" \\l {level}'), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = instr
        run._r.append(el)


def add_appendix(doc, letter, title):
    """Приложение: с новой страницы, «ПРИЛОЖЕНИЕ А» в правом верхнем углу,
    тематический заголовок по центру; в содержании – «Приложение А. Заголовок»."""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.page_break_before = True
    pf.first_line_indent = Cm(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    pf.keep_with_next = True
    add_inline(p, f"ПРИЛОЖЕНИЕ {letter}")
    add_tc(p, f"Приложение {letter}. {title}")
    t = doc.add_paragraph()
    tpf = t.paragraph_format
    tpf.first_line_indent = Cm(0)
    tpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tpf.keep_with_next = True
    add_inline(t, title)


def add_figure(doc, src_dir, path, text, number, space_before=True):
    image = (src_dir / path).resolve()
    # ширина в сантиметрах задается в подписи: ![Подпись|9](путь)
    max_width = TEXT_WIDTH_CM
    if "|" in text:
        text, w = text.rsplit("|", 1)
        max_width = float(w)
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.keep_with_next = True
    pf.space_before = Pt(LINE_PT) if space_before else Pt(0)
    pf.line_spacing = 1.0
    info = DocxImage.from_file(str(image))
    w, h = info.px_width, info.px_height
    width = min(max_width, w / 96 * 2.54)
    max_height = 21.0
    if width * h / w > max_height:
        width = max_height * w / h
    p.add_run().add_picture(str(image), width=Cm(width))
    caption(doc, f"Рисунок {number} – {text}", center=True)


def add_code(doc, code_lines):
    for n, code in enumerate(code_lines):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        # листинг не разрывается между страницами, если помещается на одну
        pf.keep_with_next = n < len(code_lines) - 1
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


TITLE_TEMPLATE = Path(__file__).resolve().parent / "title_template.docx"
STUDENT = "Закусилов"
# замены на уровне фрагментов текста (run) титульного листа из шаблона
TITLE_RUNS = {"ПрИ-30": "ПрИ-40"}
# замены целых абзацев: текст абзаца из шаблона -> новый текст (оформление первого фрагмента)
TITLE_PARAGRAPHS = {
    "ОТЧЕТ": "ПРОМЕЖУТОЧНЫЙ ОТЧЕТ",
    "«30» мая 2026 г.": "«____»_________2026 г.",
}
# руководитель от университета у Закусилова Д. – Николаев И. Е.; у Григорьевой А. –
# как в примере (Мельников А. В.). build.py дописывает замены нужного отчета.
SUPERVISOR_NIKOLAEV = {
    "Мельников Андрей Витальевич": "Николаев И. Е.",
    "д.т.н., профессор кафедры ИТиЭИ": "______________________________________",
}
# итоговый отчет по практике: по указанию кафедры руководитель от университета у всех
# групп ПрИ-4 – Митянина А. В.; вид практики – как в образце кафедры
SUPERVISOR_MITYANINA = {
    "ОТЧЕТ": "ОТЧЕТ",
    "Производственной практике \n(Технологической (проектно-технологической) практике":
        "Производственная практика\n(Технологическая (проектно-технологическая) практика)",
    "Мельников Андрей Витальевич": "Митянина Анастасия Владимировна",
    "д.т.н., профессор кафедры ИТиЭИ": "к.ф.-м.н., доцент кафедры ИТиЭИ",
}


def add_title_page(doc):
    """Копирует титульный лист студента из примера кафедры и подставляет данные."""
    from copy import deepcopy

    from docx.enum.style import WD_STYLE_TYPE
    from docx.text.paragraph import Paragraph

    style = doc.styles.add_style("Титульный лист", WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = None
    set_font(style, 12)  # при 14 пт титул шаблона не помещается на одну страницу
    spf = style.paragraph_format
    spf.line_spacing = 1.0
    spf.first_line_indent = Cm(0)
    spf.space_before = spf.space_after = Pt(0)
    spf.alignment = WD_ALIGN_PARAGRAPH.LEFT

    tpl = Document(TITLE_TEMPLATE)
    items = list(tpl.element.body.iterchildren())
    texts = ["".join(x.itertext()) for x in items]
    me = next(i for i, x in enumerate(texts) if STUDENT in x)
    first = max(i for i in range(me) if texts[i].startswith("МИНОБРНАУКИ"))
    last = next(i for i in range(me, len(texts)) if texts[i].startswith("Челябинск"))

    body = doc.element.body
    anchor = body[0] if len(body) else None
    for el in items[first:last + 1]:
        copy = deepcopy(el)
        if anchor is not None:
            anchor.addprevious(copy)
        else:
            body.append(copy)
        paras = [copy] if copy.tag == qn("w:p") else list(copy.iter(qn("w:p")))
        for p_el in paras:
            p = Paragraph(p_el, doc)
            p.style = style
            for r in p.runs:
                for a, b in TITLE_RUNS.items():
                    if a in r.text:
                        r.text = r.text.replace(a, b)
            text = p.text.strip()
            if text in TITLE_PARAGRAPHS and p.runs:
                p.runs[0].text = TITLE_PARAGRAPHS[text]
                for r in p.runs[1:]:
                    r.text = ""


def add_toc(doc):
    h = doc.add_paragraph()
    h.paragraph_format.page_break_before = True
    h.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    h.paragraph_format.first_line_indent = Cm(0)
    run = h.add_run("Содержание")
    set_font(run, 14, bold=not FINAL)
    if FINAL:
        h.paragraph_format.space_after = Pt(LINE_PT)
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run()
    toc = 'TOC \\o "1-3" \\h \\z \\u \\f' if FINAL else 'TOC \\o "1-2" \\h \\z \\u'
    for tag, text in (("begin", None), (None, toc), ("separate", None),
                      (None, None), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
            run._r.append(el)
        elif text:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
            run._r.append(el)
        else:
            t = OxmlElement("w:t")
            t.text = "Обновите оглавление: правый щелчок – «Обновить поле»."
            run._r.append(t)


def add_page_numbers(doc):
    """Номера страниц внизу по центру. Титул и содержание – первый раздел без номера,
    счет страниц идет с титульного листа."""
    from docx.enum.section import WD_SECTION

    first = doc.sections[0]
    section = doc.add_section(WD_SECTION.NEW_PAGE)
    for attr in ("page_width", "page_height", "left_margin", "right_margin", "top_margin",
                 "bottom_margin", "footer_distance"):
        setattr(section, attr, getattr(first, attr))
    section.footer.is_linked_to_previous = False
    footer = section.footer.paragraphs[0]
    footer.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.paragraph_format.first_line_indent = Cm(0)
    run = footer.add_run()
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.text = text
        run._r.append(el)
    set_font(run, 14)


def convert(src: Path, dst: Path, breaks=None):
    breaks = breaks or {}
    parts = []
    doc = setup_document()
    add_title_page(doc)
    add_toc(doc)
    add_page_numbers(doc)
    first_h1 = True
    lines = src.read_text(encoding="utf-8").splitlines()
    para: list[str] = []
    figures = tables = listings = 0
    appendix = ""  # буква приложения: рисунки в нем нумеруются «А.1», «А.2»
    i = 0
    prev_h1 = False
    prev_heading = False
    last = ""  # вид предыдущего блока: text, figure, table
    chapter = ""

    def flush():
        if para:
            add_inline(doc.add_paragraph(), " ".join(para))
            para.clear()

    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        if stripped:
            j = i - 1
            while j >= 0 and not lines[j].strip():
                j -= 1
            prev_h1 = j >= 0 and bool(re.match(r"^#\s", lines[j].strip()))
            prev_heading = j >= 0 and bool(re.match(r"^#{1,3}\s", lines[j].strip()))

        if not stripped:
            flush()
        elif m := re.match(r"^!\[(.*)\]\((.*)\)$", stripped):
            flush()
            figures += 1
            number = f"{appendix}.{figures}" if appendix else figures
            # после подписи предыдущего рисунка пустая строка уже есть
            add_figure(doc, src.parent, m.group(2), m.group(1), number,
                       space_before=not (FINAL and last == "figure"))
            last = "figure"
        elif m := re.match(r"^Таблица:\s*(.*)", stripped):
            flush()
            tables += 1
            caption(doc, f"Таблица {tables} – {m.group(1)}", center=False,
                    space_before=FINAL and not prev_heading and last == "text")
            last = "table"
        elif m := re.match(r"^Листинг:\s*(.*)", stripped):
            flush()
            listings += 1
            caption(doc, f"Листинг {listings} – {m.group(1)}", center=False,
                    space_before=FINAL and not prev_heading and last == "text")
            last = "table"
        elif FINAL and (m := re.match(r"^#\s+Приложение\s+(\S+)\.\s+(.*)", stripped)):
            flush()
            appendix, figures = m.group(1), 0
            chapter = stripped
            add_appendix(doc, appendix, m.group(2))
            last = ""
        elif stripped.startswith("```"):
            flush()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i].rstrip())
                i += 1
            add_code(doc, code)
            last = "figure"
        elif m := re.match(r"^(#{1,3})\s+(.*)", stripped):
            flush()
            h = doc.add_heading(level=len(m.group(1)))
            if len(m.group(1)) == 1:
                chapter = m.group(2)
            # каждый раздел с новой страницы (первый уже начинается с новой секции)
            if len(m.group(1)) == 1:
                h.paragraph_format.page_break_before = not first_h1
                first_h1 = False
            elif prev_h1 or (FINAL and prev_heading):
                h.paragraph_format.space_before = Pt(0)
            elif FINAL and last in ("figure", "table"):
                # после подписи рисунка или таблицы уже есть одна пустая строка
                h.paragraph_format.space_before = Pt(LINE_PT)
            add_inline(h, m.group(2), bold=not FINAL)
            last = ""
        elif stripped.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = split_row(lines[i])
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            for s in add_table(doc, rows, tables, breaks.get(tables, ())):
                parts.append((tables, s))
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
        elif m := re.match(r"^(-|\d+\.|\d+\)) (.*)", stripped):
            flush()
            text = m.group(2)
            # продолжение пункта на следующих строках с отступом
            while i + 1 < len(lines) and lines[i + 1].startswith("  ") and lines[i + 1].strip():
                i += 1
                text += " " + lines[i].strip()
            add_list_item(doc, "–" if m.group(1) == "-" else m.group(1), text)
            if chapter.startswith("Список") and not FINAL:
                # адреса источников при выравнивании по ширине дают большие пробелы
                doc.paragraphs[-1].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            last = "text"
        elif line.startswith("   ") and doc.paragraphs and not para:
            add_inline(doc.paragraphs[-1], " " + stripped)
        else:
            para.append(stripped)
            last = "text"
        i += 1
    flush()
    doc.save(dst)
    return parts


if __name__ == "__main__":
    source = Path(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else source.with_suffix(".docx")
    convert(source, target)
    print(target)
