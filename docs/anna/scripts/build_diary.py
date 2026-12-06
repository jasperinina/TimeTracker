from pathlib import Path
from zipfile import ZipFile
from copy import deepcopy
from hashlib import sha256
from lxml import etree as E

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(r'C:\Users\jaspe\Downloads\Дневник производственной практики общий (26).docx')
OUTPUT = ROOT / 'drafts' / 'practice_diary' / 'ПрИ-402_Григорьева_А_Д_Дневник_практики.docx'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'w': W}
def tag(name): return '{' + W + '}' + name

entries = [
    ('05.10–18.10', 'Изучила потребности NormDev в цифровой концентрации, проанализировала аналогичные решения.'),
    ('19.10–01.11', 'Определила функциональные требования к подсистеме, сравнила и выбрала технологии разработки.'),
    ('02.11–15.11', 'Спроектировала структуру подсистемы, хранение данных и взаимодействие с учётом времени.'),
    ('16.11–29.11', 'Спроектировала пользовательский интерфейс профилей, запуска и завершения сессии концентрации.'),
    ('30.11–30.11', 'Реализовала создание и редактирование профилей, настройку чёрных списков сайтов и приложений.'),
    ('01.12–04.12', 'Реализовала блокировку ресурсов, таймер и мягкий режим с досрочным завершением и снятием ограничений.'),
    ('05.12–08.12', 'Реализовала настройку белых списков сайтов и приложений в профилях концентрации.'),
    ('09.12–13.12', 'Протестировала подсистему: блокировку запрещённых и доступность разрешённых ресурсов; исправила ошибки.'),
]

with ZipFile(SOURCE) as z:
    data = z.read('word/document.xml')
    doc = E.fromstring(data)
    body = doc.find('w:body', NS)
    title = body.findall('w:p', NS)[0]
    for t in title.findall('.//w:t', NS):
        if t.text and '___' in t.text:
            t.text = 'Производственная практика (Технологическая (проектно-технологическая) практика)'
    fio = body.findall('w:p', NS)[2]
    for t in fio.findall('.//w:t', NS):
        if t.text and '___' in t.text:
            t.text = 'Григорьева Анна Дмитриевна'

    table = body.find('w:tbl', NS)
    rows = table.findall('w:tr', NS)
    def fill(cell, text):
        p = cell.find('w:p', NS)
        runs = p.findall('w:r', NS)
        if runs:
            for r in runs:
                for t in r.findall('w:t', NS): t.text = ''
            r = runs[0]
        else:
            r = E.SubElement(p, tag('r'))
            props = p.find('w:pPr/w:rPr', NS)
            if props is not None:
                props = deepcopy(props)
                # The empty slot retains blue italic prompt formatting. Use
                # the black, regular completed-entry text from this template.
                for x in props.findall('w:i', NS) + props.findall('w:color', NS):
                    props.remove(x)
                r.append(props)
        texts = r.findall('w:t', NS)
        t = texts[0] if texts else E.SubElement(r, tag('t'))
        t.text = text
    for i, (dates, text) in enumerate(entries, 1):
        cells = rows[i].findall('w:tc', NS)
        fill(cells[0], str(i))
        fill(cells[1], '30.11' if dates == '30.11–30.11' else dates)
        fill(cells[2], text)
    # Remove explanatory non-printing template prompts, retaining page setup.
    after_table = False
    trailing = []
    for child in list(body):
        if child is table:
            after_table = True
        elif after_table and child.tag == tag('p'):
            trailing.append(child)
    # Retain the final original empty paragraph; omit prompt text and its
    # trailing blank lines so they do not create an empty second page.
    for child in trailing[:-1]:
        body.remove(child)
    updated = E.tostring(doc, xml_declaration=True, encoding='UTF-8', standalone=True)
    with ZipFile(OUTPUT, 'w') as out:
        for item in z.infolist():
            out.writestr(item, updated if item.filename == 'word/document.xml' else z.read(item.filename))

with ZipFile(SOURCE) as a, ZipFile(OUTPUT) as b:
    changed = [n for n in a.namelist() if a.read(n) != b.read(n)]
    assert changed == ['word/document.xml'], changed
    original = E.fromstring(a.read('word/document.xml'))
    final = E.fromstring(b.read('word/document.xml'))
    for xpath in ['//w:sectPr', '//w:tblPr', '//w:tblGrid', '//w:tcPr']:
        assert [E.tostring(x) for x in original.xpath(xpath, namespaces=NS)] == [E.tostring(x) for x in final.xpath(xpath, namespaces=NS)], xpath

(ROOT / 'drafts' / 'practice_diary.md').write_text(
    f'# Дневник практики\n\nИсточник: {SOURCE}\nSHA256: {sha256(SOURCE.read_bytes()).hexdigest()}\n'
    'Шаблон: одна страница A4, одна секция, поля и геометрия таблицы сохраняются. '
    'Times New Roman: заголовок и ФИО 14 пт, основной стиль 12 пт; '
    'пустой слот описания содержит размер 11 пт, интервал 1,5. '
    'Шрифты, размеры, интервалы, выравнивание, границы и ширины не изменять.\n'
    'Редактируемые места: вид практики, ФИО, номер/дата/описание восьми работ. '
    'Отметки «Выполнено» и строка подписи сохранены. Синие пояснения шаблона удалены. '
    'Все части пакета кроме word/document.xml сохранены побайтно; '
    'параметры секции, таблицы, сетки и ячеек сверены.\n'
    'Даты этапов — предложенное распределение в сроках 05.10–13.12.2026, '
    'а не подтверждённый журнал ежедневных действий. Записи после 04.12 — план до окончания практики.\n',
    encoding='utf-8')
print(OUTPUT)
print('Changed package parts:', changed)
