"""Учебные материалы защиты; не изменяет утверждённый отчёт или приложение.

Запуск: встроенный Python с reportlab, pypdf, pypdfium2 и Pillow.
Содержание редактируется в defense_materials.json рядом со скриптом.
"""
import io
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, KeepTogether, Preformatted, CondPageBreak,
)
from defense_visuals import Diagram, VISUALS
from pypdf import PdfReader, PdfWriter
import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'docs/anna/drafts/defense'
QA = ROOT / 'docs/anna/drafts/qa/defense-technical-20261210'
PAGE_WIDTH, PAGE_HEIGHT = 360, 640
MARGIN = 18
CONTENT_WIDTH = PAGE_WIDTH - MARGIN * 2
FONT = Path('C:/Windows/Fonts')
pdfmetrics.registerFont(TTFont('Guide', str(FONT / 'arial.ttf')))
pdfmetrics.registerFont(TTFont('Guide-Bold', str(FONT / 'arialbd.ttf')))
pdfmetrics.registerFont(TTFont('Guide-Italic', str(FONT / 'ariali.ttf')))
pdfmetrics.registerFont(TTFont('Guide-Code', str(FONT / 'consola.ttf')))
pdfmetrics.registerFontFamily('Guide', normal='Guide', bold='Guide-Bold', italic='Guide-Italic', boldItalic='Guide-Bold')
INK = colors.HexColor('#1D2939')
BLUE = colors.HexColor('#24496C')
styles = {
    'body': ParagraphStyle('body',fontName='Guide',fontSize=14.5,leading=20.5,textColor=INK,spaceAfter=11,splitLongWords=True,allowWidows=0,allowOrphans=0),
    'title': ParagraphStyle('title',fontName='Guide-Bold',fontSize=24,leading=29,textColor=BLUE,spaceAfter=15),
    'h1': ParagraphStyle('h1',fontName='Guide-Bold',fontSize=19,leading=24,textColor=BLUE,spaceBefore=12,spaceAfter=12,keepWithNext=True),
    'h2': ParagraphStyle('h2',fontName='Guide-Bold',fontSize=16,leading=21,textColor=INK,spaceBefore=11,spaceAfter=7,keepWithNext=True),
    'note': ParagraphStyle('note',fontName='Guide-Italic',fontSize=13.4,leading=19,textColor=colors.HexColor('#475467'),spaceAfter=11,allowWidows=0,allowOrphans=0),
    'explain': ParagraphStyle('explain',fontName='Guide',fontSize=13.4,leading=19,textColor=BLUE,spaceBefore=5,spaceAfter=14,leftIndent=7,rightIndent=7,backColor=colors.HexColor('#EDF3F8'),borderPadding=5,allowWidows=0,allowOrphans=0),
    'small': ParagraphStyle('small',fontName='Guide',fontSize=12,leading=17,textColor=INK,spaceAfter=9,splitLongWords=True,allowWidows=0,allowOrphans=0),
    'card': ParagraphStyle('card',fontName='Guide',fontSize=14.5,leading=20.5,textColor=INK,spaceAfter=9,leftIndent=8,borderPadding=5,borderColor=colors.HexColor('#D6DEE5'),borderWidth=0.5),
    'visual-title': ParagraphStyle('visual-title',fontName='Guide-Bold',fontSize=18,leading=22,textColor=BLUE,spaceAfter=8),
    'visual-text': ParagraphStyle('visual-text',fontName='Guide',fontSize=12.5,leading=17,textColor=INK,spaceAfter=7),
    'code-block': ParagraphStyle('code-block',fontName='Guide-Code',fontSize=12,leading=19,textColor=BLUE,spaceBefore=10,spaceAfter=15,leftIndent=5,backColor=colors.HexColor('#EDF3F8'),borderPadding=5),
}

def markup(text):
    text = text.translate(str.maketrans({'—':'-','–':'-','‑':'-','−':'-'}))
    text = escape(text)
    text = re.sub(r'\*\*(.*?)\*\*',r'<b>\1</b>',text)
    return text.replace('\n','<br/>')

def para(text, kind='body'):
    return Paragraph(markup(text),styles[kind])

def records(rows):
    """Таблица превращается в записи без горизонтальной прокрутки."""
    headings=rows[0]
    result=[]
    for row in rows[1:]:
        value='**'+str(row[0])+'**\n'+'\n'.join(f'{label}: {cell}' for label,cell in zip(headings[1:],row[1:]))
        result.append(KeepTogether([para(value,'card')]))
    return result

def anchor_heading(text, key):
    return Paragraph(f'<a name="{key}"/>'+markup(text),styles['h1'])

class MobileDoc(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if isinstance(flowable,Paragraph) and hasattr(flowable,'guide_key'):
            self.section_pages[flowable.guide_key]=self.page-1

def heading(text,key):
    p=anchor_heading(text,key)
    p.guide_key=key
    return p

def visual_pages(book):
    """Одна схема с пояснением и самопроверкой на каждой мобильной странице."""
    result=[]
    for spec in VISUALS[book['file'][:2]]:
        result.append(PageBreak())
        key='visual-'+spec['id']
        p=Paragraph(f'<a name="{key}"/>'+markup(spec['title']),styles['visual-title'])
        p.guide_key=key
        content=[p,para(f'Наглядно · к разделу {spec["section"]}','visual-text'),
                 para(spec['intro'],'visual-text')]
        if spec['kind']=='code':
            content.append(Preformatted('\n'.join(spec['code']),styles['code-block']))
            content.extend(para(t,'visual-text') for t in spec['explain'])
        else:
            content.extend([Diagram(spec),Spacer(1,7)])
        content.extend([
            para('**Ключевой вывод:** '+spec['memory'],'visual-text'),
            para('**Вопрос для защиты:** '+spec['question'],'visual-text'),
            para('**Ответ:** '+spec['answer'],'visual-text'),
        ])
        # Fail explicitly instead of splitting an illustration across two screens.
        total=0
        for item in content:
            _,h=item.wrap(CONTENT_WIDTH-12,586)
            total+=h+item.getSpaceBefore()+item.getSpaceAfter()
        assert total <= 574, (spec['id'], total)
        result.extend(content)
    return result

def footer(label):
    def paint(canvas,doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor('#D6DEE5'))
        canvas.line(MARGIN,24,PAGE_WIDTH-MARGIN,24)
        canvas.setFillColor(colors.HexColor('#667085'))
        canvas.setFont('Guide',8)
        canvas.setFillColor(BLUE)
        canvas.drawString(MARGIN,12,'Содержание')
        canvas.linkRect('', 'contents', (MARGIN,7,MARGIN+70,23),relative=0,thickness=0)
        canvas.setFillColor(colors.HexColor('#667085'))
        canvas.drawCentredString(PAGE_WIDTH/2,12,label.split(' · ')[0]+' · Для телефона')
        canvas.drawRightString(PAGE_WIDTH-MARGIN,12,str(doc.page))
        canvas.restoreState()
    return paint

def build(book):
    story=[para('ПОДГОТОВКА К ЗАЩИТЕ','small'),Spacer(1,12),para(book['title'],'title'),para(book['intro']),para('Для Анны Григорьевой\nВерсия для телефона · 10.12.2026','note'),Paragraph('<link href="#contents" color="#24496C">Открыть содержание →</link>',styles['body']),para('Материалы для изучения. Утверждённый отчёт не изменяется.','note'),PageBreak()]
    story.append(heading('Содержание','contents'))
    story.append(para('Нажми на раздел, чтобы перейти к нему. В просмотрщике PDF также доступны закладки.','note'))
    for i,sec in enumerate(book['sections'],1):
        story.append(Paragraph(f'<link href="#sec-{i}" color="#24496C">'+markup(f'{i}. {sec["title"]}')+'</link>',styles['body']))
    story.append(Paragraph('<link href="#visual-'+VISUALS[book['file'][:2]][0]['id']+'" color="#24496C">Схемы, рисунки и разбор кода</link>',styles['body']))
    story.append(Paragraph('<link href="#sources" color="#24496C">Основания и источники</link>',styles['body']))
    story.append(PageBreak())
    story.append(para('Как пользоваться','h1'))
    story.extend(para(x) for x in book['route'])
    story.append(para('Примеры условные, подтверждённые испытания обозначены отдельно. Ответы от первого лица сформулированы в женском роде. Термины объясняются рядом с соответствующими абзацами.','note'))
    story.append(para('Схемы сопоставляйте с кодом. Для каждого механизма разберите успешный сценарий, частичный отказ и восстановление.','note'))
    story.append(PageBreak())
    for i,sec in enumerate(book['sections'],1):
        story.append(CondPageBreak(160))
        story.append(heading(f'{i}. {sec["title"]}',f'sec-{i}'))
        for index,item in enumerate(sec['items']):
            start=len(story)
            if isinstance(item,str):
                story.append(para(item))
            elif 'table' in item:
                story.extend(records(item['table']))
                story.append(Spacer(1,6))
            elif 'note' in item:
                story.append(para('Пояснение. '+item['note'],'note'))
            elif 'explain' in item:
                story.append(para('**Деталь реализации.** '+item['explain'],'explain'))
            elif 'answer' in item:
                story.append(para('Как ответить: '+item['answer']))
            elif 'h2' in item:
                story.append(para(item['h2'],'h2'))
            elif 'code' in item:
                story.append(para('Где смотреть в проекте: '+item['code'],'small'))
            elif 'break' in item:
                story.append(PageBreak())
            if index+1<len(sec['items']) and isinstance(sec['items'][index+1],dict) and 'explain' in sec['items'][index+1]:
                # Keep the term and its explanation together whenever they fit.
                if len(story)>start and isinstance(story[-1],Paragraph):
                    story[-1].keepWithNext=True
    story.extend(visual_pages(book))
    story.append(PageBreak())
    story.append(heading('Основания и источники','sources'))
    story.append(para('Код проверен в рабочей копии проекта на коммите 524b10e. Утверждённый отчёт прочитан из файла «Отчет, ПрИ-402 Григорьева.docx», предоставленного Анной; он не изменялся. Объяснение фактического поведения основано на коде, а не на наличии будущих полей в БД.','small'))
    for label,url in book['sources']:
        if url.startswith('https://'):
            story.append(Paragraph(f'{escape(label)}<br/><link href="{escape(url)}" color="#24496C">{escape(url)}</link>',styles['small']))
        else:
            story.append(para(label+'\n'+url,'small'))
    story.append(para('Веб-источники просмотрены 10.12.2026. Сведения поставщиков описывают заявленные возможности, а не результаты наших независимых испытаний их продуктов.','note'))
    path=OUT/book['file']
    doc=MobileDoc(str(path),pagesize=(PAGE_WIDTH,PAGE_HEIGHT),rightMargin=MARGIN,leftMargin=MARGIN,topMargin=20,bottomMargin=34,title=book['title'],author='Анна Григорьева')
    doc.section_pages={}
    doc.build(story,onFirstPage=footer(book['short']),onLaterPages=footer(book['short']))
    reader=PdfReader(path)
    texts=[p.extract_text() or '' for p in reader.pages]
    assert all(t.strip() for t in texts)
    assert all('\ufffd' not in t and '\u25a0' not in t for t in texts)
    assert 'Сноски и словарь' not in '\n'.join(texts)
    assert not re.search(r'\[(?:S)?\d+\]', '\n'.join(texts))
    writer=PdfWriter()
    writer.clone_document_from_reader(reader)
    writer.add_outline_item('Содержание',doc.section_pages['contents'])
    for i,sec in enumerate(book['sections'],1):
        label=f'{i}. {sec["title"]}'
        writer.add_outline_item(label,doc.section_pages[f'sec-{i}'])
    specs=VISUALS[book['file'][:2]]
    parent=writer.add_outline_item('Схемы и разбор кода',doc.section_pages['visual-'+specs[0]['id']])
    for spec in specs:
        writer.add_outline_item(spec['title'],doc.section_pages['visual-'+spec['id']],parent=parent)
    writer.add_outline_item('Основания и источники',doc.section_pages['sources'])
    writer.page_layout='/SinglePage'
    stream=io.BytesIO();writer.write(stream);path.write_bytes(stream.getvalue())
    pngs=QA/path.stem;pngs.mkdir(exist_ok=True)
    for previous in pngs.glob('page-*.png'):
        previous.unlink()
    pdf=pdfium.PdfDocument(path)
    for i in range(len(pdf)):
        page=pdf[i];bitmap=page.render(scale=1.35);image=bitmap.to_pil();image.save(pngs/f'page-{i+1:02}.png');bitmap.close();page.close()
    pdf.close()
    return {'file':str(path),'pages':len(texts),'words':sum(len(t.split()) for t in texts),
            'visual_pages':{spec['id']:doc.section_pages['visual-'+spec['id']]+1 for spec in specs}}

def main():
    OUT.mkdir(parents=True,exist_ok=True);QA.mkdir(parents=True,exist_ok=True)
    books=json.loads(Path(__file__).with_name('defense_materials.json').read_text(encoding='utf-8'))
    result=[build(b) for b in books]
    (QA/'build-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
