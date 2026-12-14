"""Проверка учебных PDF и контакты изменившихся страниц для визуального просмотра."""
import hashlib
import json
import re
from pathlib import Path

import pdfplumber
from PIL import Image, ImageDraw
from pypdf import PdfReader

from defense_visuals import VISUALS

ROOT=Path(__file__).resolve().parents[3]
QA=ROOT/'docs/anna/drafts/qa/defense-technical-20261210'
PREVIOUS=ROOT/'docs/anna/drafts/qa/defense-inline-20261210'


def norm(text):
    text=text.translate(str.maketrans({'—':'-','–':'-','‑':'-','−':'-'})).replace('**','')
    return re.sub(r'\s+','',text)


def originals(book):
    yield book['title']
    yield book['intro']
    yield from book['route']
    for sec in book['sections']:
        yield sec['title']
        for item in sec['items']:
            if isinstance(item,str):
                yield item
            elif 'table' in item:
                for row in item['table'][1:]:
                    yield from map(str,row)
            else:
                for kind in ('note','explain','answer','h2','code'):
                    if kind in item:
                        yield item[kind]
    for label,url in book['sources']:
        yield label
        yield url


def outline_count(items):
    return sum(outline_count(item) if isinstance(item,list) else 1 for item in items)


def main():
    books=json.loads(Path(__file__).with_name('defense_materials.json').read_text(encoding='utf-8'))
    builds=json.loads((QA/'build-result.json').read_text(encoding='utf-8'))
    contacts=QA/'contacts';contacts.mkdir(exist_ok=True)
    results=[]
    for book,build in zip(books,builds):
        path=Path(build['file'])
        reader=PdfReader(path)
        texts=[]
        char_errors=[]
        with pdfplumber.open(path) as pdf:
            for index,page in enumerate(pdf.pages):
                assert (float(page.width),float(page.height))==(360,640)
                texts.append(page.crop((0,0,360,606)).extract_text(layout=False) or '')
                for c in page.chars:
                    if c['text'].strip() and (c['x0'] < 17 or c['x1'] > 344 or c['top'] < 17 or c['bottom'] > 634):
                        char_errors.append((index+1,c['text'],c['x0'],c['x1'],c['top'],c['bottom']))
        assert not char_errors, (path.name,char_errors[:10])
        full=norm('\n'.join(texts))
        assert not re.search(r'\[(?:S)?\d+\]', '\n'.join(texts)),path.name
        assert 'Сноски и словарь' not in '\n'.join(texts)
        for text in originals(book):
            assert norm(text) in full,(path.name,text[:100])
        assert 'Простыми словами' not in '\n'.join(texts)
        specs=VISUALS[path.name[:2]]
        for spec in specs:
            number=build['visual_pages'][spec['id']]
            page_text=norm(texts[number-1])
            for field in ('title','intro','memory','question','answer'):
                assert norm(spec[field]) in page_text,(spec['id'],field)
            for line in spec.get('code',[]):
                assert norm(line) in page_text,(spec['id'],line)
        assert outline_count(reader.outline)==len(book['sections'])+3+len(specs)
        links=0
        for page in reader.pages:
            for ref in page.get('/Annots',[]):
                obj=ref.get_object()
                if obj.get('/Subtype')!='/Link':
                    continue
                links+=1
                if '/Dest' in obj:
                    dest=obj['/Dest']
                    assert isinstance(dest,list) and dest[0].get_object().get('/Type')=='/Page'
        assert links >= len(reader.pages)+len(book['sections'])+3
        # Match previously inspected pages despite pagination shifts. The rest
        # are collected for a fresh visual review.
        old_images={}
        for p in (PREVIOUS/path.stem).glob('page-*.png'):
            with Image.open(p) as image:
                body=image.convert('RGB').crop((0,0,image.width,818))
                old_images[hashlib.sha256(body.tobytes()).hexdigest()]=p.name
        changed=[];identical=0
        for p in sorted((QA/path.stem).glob('page-*.png')):
            with Image.open(p) as image:
                body=image.convert('RGB').crop((0,0,image.width,818))
                digest=hashlib.sha256(body.tobytes()).hexdigest()
            if digest in old_images:
                identical+=1
            else:
                changed.append(p)
        actual={int(p.stem.split('-')[1]) for p in changed}
        for previous in contacts.glob(f'{path.stem}-*.jpg'):
            previous.unlink()
        for start in range(0,len(changed),8):
            rows=(min(8,len(changed)-start)+1)//2
            sheet=Image.new('RGB',(800,720*rows),'#E0E6EB')
            draw=ImageDraw.Draw(sheet)
            for offset,p in enumerate(changed[start:start+8]):
                with Image.open(p) as im:
                    im=im.convert('RGB').resize((390,693),Image.Resampling.LANCZOS)
                    x=(offset%2)*400+5;y=(offset//2)*720+22
                    sheet.paste(im,(x,y))
                    draw.text((x,y-18),f'{path.name[:2]} / page {int(p.stem.split("-")[1])}',fill='#1D2939')
            sheet.save(contacts/f'{path.stem}-{start//8+1}.jpg',quality=90)
        results.append(dict(file=path.name,pages=len(reader.pages),content_preserved=True,
                            bounds_errors=0,footnotes=False,links=links,visual_pages=build['visual_pages'],
                            inline_explanations=sum('explain' in item for sec in book['sections'] for item in sec['items'] if isinstance(item,dict)),
                            unchanged_body_rasters=identical,review_pages=sorted(actual)))
    approved=Path('C:/My/Study/диплом документы/Отчет, ПрИ-402 Григорьева.docx')
    assert hashlib.sha256(approved.read_bytes()).hexdigest()=='2ec94bace82de034ef148ea3828a1af414f861768b8f50f91a081245e022dfa3'
    source=(ROOT/'app/focus/domain/sessions.py').read_text(encoding='utf-8')
    for line in VISUALS['03'][-1]['code']:
        assert line in source
    rules=(ROOT/'app/focus/browser/extension/rules.js').read_text(encoding='utf-8')
    assert norm(''.join(VISUALS['06'][-1]['code'])) in norm(rules)
    questions=[item['h2'] for sec in books[5]['sections'] for item in sec['items']
               if isinstance(item,dict) and 'h2' in item]
    assert [int(re.match(r'\d+',q).group()) for q in questions]==list(range(1,46))
    (QA/'validation.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False))


if __name__=='__main__':
    main()
