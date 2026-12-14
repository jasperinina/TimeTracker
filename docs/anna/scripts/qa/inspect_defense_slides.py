"""Чтение и рендер презентации Анны; исходный PDF не изменяется."""
import hashlib
import json
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[4]
SOURCE = Path('C:/My/Study/диплом документы/защита.pdf')
OUT = ROOT / 'docs/anna/drafts/qa/presentation-review-20261212'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    OUT.mkdir(parents=True, exist_ok=True)
    before = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    reader = PdfReader(SOURCE)
    pages = [{'page': i + 1, 'text': page.extract_text() or ''}
             for i, page in enumerate(reader.pages)]
    (OUT / 'extracted.json').write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding='utf-8')
    document = pdfium.PdfDocument(SOURCE)
    for i in range(len(document)):
        page = document[i]
        bitmap = page.render(scale=1440 / page.get_width())
        bitmap.to_pil().convert('RGB').save(OUT / f'slide-{i + 1:02}.png')
        bitmap.close()
        page.close()
    document.close()
    for start in range(0, len(pages), 4):
        sheet = Image.new('RGB', (1480, 890), '#e0e6eb')
        draw = ImageDraw.Draw(sheet)
        for offset in range(min(4, len(pages) - start)):
            n = start + offset + 1
            with Image.open(OUT / f'slide-{n:02}.png') as im:
                im.thumbnail((720, 405))
                x = 10 + (offset % 2) * 740
                y = 30 + (offset // 2) * 445
                sheet.paste(im, (x, y))
                draw.text((x, y - 20), f'Slide {n}', fill='#1D2939')
        sheet.save(OUT / f'contact-{start // 4 + 1:02}.jpg', quality=94)
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == before
    (OUT / 'source.json').write_text(json.dumps({'source': str(SOURCE), 'sha256': before,
        'pages': len(pages), 'source_unchanged': True}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'pages': len(pages), 'sha256': before}, ensure_ascii=False))
    for page in pages:
        print(f"\nSLIDE {page['page']}\n{page['text']}")


if __name__ == '__main__':
    main()
