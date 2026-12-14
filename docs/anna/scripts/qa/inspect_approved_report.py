"""Чтение утверждённого отчёта без изменения исходного DOCX."""
import hashlib
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

ROOT = Path(__file__).resolve().parents[4]
SOURCE = Path('C:/My/Study/диплом документы/Отчет, ПрИ-402 Григорьева.docx')
OUT = ROOT / 'docs/anna/drafts/qa/report-preparation-20261212'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    OUT.mkdir(parents=True, exist_ok=True)
    before = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    document = Document(SOURCE)
    blocks = []
    for element in document.element.body:
        if element.tag.endswith('}p'):
            p = Paragraph(element, document)
            if p.text.strip():
                blocks.append({'index': len(blocks), 'kind': 'paragraph',
                               'style': p.style.name, 'text': p.text.strip()})
        elif element.tag.endswith('}tbl'):
            table = Table(element, document)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            blocks.append({'index': len(blocks), 'kind': 'table', 'rows': rows})
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == before
    (OUT / 'report-blocks.json').write_text(json.dumps(blocks, ensure_ascii=False, indent=2), encoding='utf-8')
    result = {'source': str(SOURCE), 'sha256': before, 'source_unchanged': True,
              'blocks': len(blocks), 'tables': len(document.tables),
              'headings': [b for b in blocks if b['kind'] == 'paragraph' and
                           ('heading' in b['style'].lower() or
                            re.match(r'^\d+(?:\.\d+)*\s', b['text']))]}
    (OUT / 'source.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
