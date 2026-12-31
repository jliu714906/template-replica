# pip install python-docx python-pptx openpyxl lxml
from pathlib import Path
from tempfile import TemporaryDirectory
from docx import Document
from pptx import Presentation
from openpyxl import Workbook, load_workbook
from replica import process
import json

with TemporaryDirectory() as d:
    src = Path(d)/'a.docx'
    out = Path(d)/'b.docx'
    doc = Document()
    p = doc.add_paragraph()
    p.add_run('项目名称：').bold = True
    p.add_run('春季展会')
    doc.add_paragraph('负责人：小林')
    doc.save(src)
    key = next(iter(process(src)))
    process(src,{key:['项目名称：','夏季展会']},out)
    result = Document(out)
    assert result.paragraphs[0].runs[0].bold and result.paragraphs[0].text=='项目名称：夏季展会'
    assert result.paragraphs[1].text=='负责人：小林'
    src = src.with_suffix('.pptx')
    out = out.with_suffix('.pptx')
    slides = Presentation()
    slides.slides.add_slide(slides.slide_layouts[0]).shapes.title.text='旧标题'
    slides.save(src)
    process(src,{next(iter(process(src))):'新标题'},out)
    assert Presentation(out).slides[0].shapes.title.text=='新标题'
    src = src.with_suffix('.xlsx')
    out = out.with_suffix('.xlsx')
    book = Workbook()
    book.active.append(['旧值','=1+2'])
    book.save(src)
    process(src,{next(iter(process(src))):'新值'},out)
    assert list(load_workbook(out).active.values)==[('新值','=1+2')]
    print('DOCX PPTX XLSX passed')
