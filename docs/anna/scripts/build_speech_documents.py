"""Word для ПК и телефонный PDF из одного согласованного Markdown."""
import hashlib
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

import build_defense_priority as mobile

sys.stdout.reconfigure(encoding='utf-8')
ROOT = mobile.ROOT
OUT = ROOT / 'docs/anna/drafts/defense'
SOURCE = OUT / 'speech_by_slides_20261213.md'
QA = ROOT / 'docs/anna/drafts/qa/speech-documents-20261213'
DOCX = OUT / 'speech_by_slides_pc_20261213.docx'
PDF = 'speech_by_slides_mobile_20261213.pdf'


def parse():
    text = SOURCE.read_text(encoding='utf-8')
    chunks = re.split(r'^## (Слайд \d+\..*)$', text, flags=re.M)
    slides = []
    for title, body in zip(chunks[1::2], chunks[2::2]):
        speech, notes = body.split('### Уточнения и дополнительные вопросы')
        speech = speech.split('### Текст выступления', 1)[1].strip()
        bullets = [v.strip() for v in re.split(r'^- ', notes.strip(), flags=re.M) if v.strip()]
        slides.append({'title': title, 'speech': speech, 'notes': bullets})
    assert len(slides) == 11
    return slides


def runs(paragraph, text):
    for i, part in enumerate(re.split(r'\*\*(.*?)\*\*', text)):
        run = paragraph.add_run(part)
        run.bold = i % 2 == 1


def word(slides):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.top_margin = sec.bottom_margin = Inches(0.8)
    sec.left_margin = sec.right_margin = Inches(0.9)
    sec.header_distance = sec.footer_distance = Inches(0.35)
    for name in ['Normal', 'Title', 'Heading 1', 'Heading 2', 'List Bullet', 'Header', 'Footer']:
        st = doc.styles[name]
        st.font.name = 'Times New Roman'
        st.font.color.rgb = RGBColor(0, 0, 0)
        st.font.size = Pt(12)
        rf = st.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ['asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme']:
            rf.attrib.pop(qn('w:' + attr), None)
        for attr in ['ascii', 'hAnsi', 'eastAsia', 'cs']:
            rf.set(qn('w:' + attr), 'Times New Roman')
    normal = doc.styles['Normal'].paragraph_format
    normal.line_spacing = 1.1
    normal.space_after = Pt(6)
    normal.widow_control = True
    for name, size in [('Title', 18), ('Heading 1', 15), ('Heading 2', 12)]:
        st = doc.styles[name]
        st.font.size = Pt(size)
        st.font.bold = True
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.space_before = Pt(10)
        st.paragraph_format.space_after = Pt(6)
    for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
        border.set(qn('w:val'), 'nil')
    doc.styles['List Bullet'].paragraph_format.space_after = Pt(6)
    doc.styles['List Bullet'].paragraph_format.line_spacing = 1.1
    doc.styles['List Bullet'].paragraph_format.widow_control = True
    head = sec.header.paragraphs[0]
    head.text = 'TimeTracker. Подготовка Анны Григорьевой'
    head.style = doc.styles['Header']
    for r in head.runs:
        r.font.size = Pt(10)
    footer = sec.footer.paragraphs[0]
    footer.alignment = 1
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'), 'PAGE')
    footer._p.append(field)
    doc.add_paragraph('Защита по слайдам', 'Title')
    doc.add_paragraph('Анна Григорьева. 13 декабря 2026 года.')
    doc.add_paragraph('В докладе читай только «Текст выступления». Уточнения предназначены для ответов комиссии. Основной текст — около пяти минут с паузами; точное время проверь чтением вслух.')
    for i, slide in enumerate(slides):
        h = doc.add_paragraph(slide['title'], 'Heading 1')
        if i:
            h.paragraph_format.page_break_before = True
        doc.add_paragraph('Текст выступления', 'Heading 2')
        runs(doc.add_paragraph(), slide['speech'])
        doc.add_paragraph('Уточнения и дополнительные вопросы', 'Heading 2')
        for note in slide['notes']:
            p = doc.add_paragraph(style='List Bullet')
            runs(p, note)
    doc.core_properties.title = 'TimeTracker. Защита по слайдам'
    doc.core_properties.author = 'Анна Григорьева'
    doc.core_properties.subject = 'Текст выступления и ответы на дополнительные вопросы'
    doc.save(DOCX)
    reopened = Document(DOCX)
    saved = '\n'.join(p.text for p in reopened.paragraphs)
    for s in slides:
        for value in [s['title'], s['speech'], *s['notes']]:
            assert value.replace('**', '') in saved


def height(title, items):
    flowables = [mobile.p(title, 'p-title')] + [mobile.p(x) for x in items]
    return sum(f.wrap(312, 580)[1] + f.getSpaceBefore() + f.getSpaceAfter() for f in flowables)


def phone(slides):
    pages = [mobile.page('Защита по слайдам',
              'Анна Григорьева\nТекст выступления и ответы на вопросы.',
              'Для доклада читай только страницы «Текст выступления». Пояснения предназначены для обсуждения. Ориентир — около пяти минут, точное время проверь чтением вслух.')]
    topics = []
    for slide in slides:
        num = re.search(r'Слайд (\d+)', slide['title'])[1]
        topics.append((len(pages), slide['title']))
        pages.append(mobile.page(slide['title'], '**Текст выступления**', slide['speech']))
        batch = []
        part = 1
        for note in slide['notes']:
            title = f'Слайд {num}. Уточнения' + (f' ({part})' if part > 1 else '')
            if batch and height(title, batch + [note]) > 560:
                pages.append(mobile.page(title, *batch))
                batch = []
                part += 1
            batch.append(note)
        if batch:
            title = f'Слайд {num}. Уточнения' + (f' ({part})' if part > 1 else '')
            pages.append(mobile.page(title, *batch))
    pages[0]['body'].append({'topics': topics})
    mobile.OUT = OUT
    mobile.QA = QA
    mobile.PREVIOUS_QA = QA / 'no-previous'
    result = mobile.build(PDF, pages, 'Защита по слайдам')
    (QA / 'mobile-materials.json').write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def snapshot():
    folders = ['app', 'tests', 'docs/denis', 'docs/anna/university']
    files = [p for f in folders for p in (ROOT / f).rglob('*')
             if p.is_file() and '__pycache__' not in p.parts]
    files += [p for p in OUT.rglob('*.pdf') if p.name != PDF]
    files += [SOURCE, ROOT.parent / 'диплом документы/защита.pdf',
              ROOT.parent / 'диплом документы/Отчет, ПрИ-402 Григорьева.docx']
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def main():
    QA.mkdir(parents=True, exist_ok=True)
    before = snapshot()
    slides = parse()
    word(slides)
    result = phone(slides)
    assert snapshot() == before
    report = {'docx': str(DOCX), 'mobile_pdf': result,
              'source_slides': len(slides),
              'speech_words': sum(len(s['speech'].split()) for s in slides),
              'protected_files_unchanged': len(before), 'protected_hashes': before}
    (QA / 'validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'protected_hashes'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
