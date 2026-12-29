"""Build and verify 2x2 long-edge duplex Hanzi flashcards."""
import csv, io
from pathlib import Path
from PIL import Image
from docx import Document
from docx.enum.section import WD_SECTION
from docx.shared import Mm,Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT,WD_TABLE_ALIGNMENT,WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from hashlib import sha256
import os
def plan(seq):
    for i in range(0,len(seq),4):
        v=list(seq[i:i+4])
        v+=[None]*(4-len(v))
        yield v
        yield [v[j] for j in [1,0,3,2]]
def build(rows,batch,output):
    hashes={}
    doc=Document()
    st=doc.styles['Normal']
    st.font.size=Pt(1);pr=st.paragraph_format
    pr.space_before=pr.space_after=Pt(0);pr.line_spacing=1
    doc.core_properties.title='小学识字卡 · A4 双面'
    doc.core_properties.author='认字卡片'
    for i,page in enumerate(plan(rows)):
        sec=doc.add_section(WD_SECTION.NEW_PAGE) if i else doc.sections[0]
        sec.page_width=Mm(210);sec.page_height=Mm(297)
        sec.top_margin=sec.bottom_margin=Mm(12)
        sec.left_margin=sec.right_margin=Mm(10)
        sec.header_distance=sec.footer_distance=Mm(5)
        tb=doc.add_table(rows=2,cols=2);tb.autofit=False;tb.alignment=WD_TABLE_ALIGNMENT.CENTER
        for col in tb.columns:col.width=Mm(95)
        margins=OxmlElement('w:tblCellMar')
        for side in ['top','left','bottom','right']:
            edge=OxmlElement('w:'+side);edge.set(qn('w:w'),'0');edge.set(qn('w:type'),'dxa');margins.append(edge)
        tb._tbl.tblPr.append(margins)
        for j,row in enumerate(tb.rows):
            row.height=Mm(135);row.height_rule=WD_ROW_HEIGHT_RULE.EXACTLY
            row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
            for l,cell in enumerate(row.cells):
                cell.width=Mm(95);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p=cell.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.CENTER
                # Fixed line spacing raises the inline picture baseline by ~20% in Word.
                # Use single spacing, no document grid and clearance for the descent.
                p.paragraph_format.line_spacing=1.0
                grid=OxmlElement('w:snapToGrid');grid.set(qn('w:val'),'0')
                p._p.get_or_add_pPr().insert(0,grid)
                item=page[j*2+l]
                if item is None:
                    continue
                index, rowdata=item
                c=rowdata['汉字']
                side='hanzi_back' if i%2 else 'hanzi_front'
                src=batch/side/f'c{index:03d}_{c}.png'
                with Image.open(src) as im:
                    if im.size!=(1150,1634):
                        raise ValueError(f'Unexpected card dimensions for {src}')
                    if i%2:
                        blob=src.read_bytes()
                    else:
                        buf=io.BytesIO()
                        im.convert('RGB').save(buf,format='JPEG',quality=93,subsampling=0)
                        blob=buf.getvalue()
                run=p.add_run()
                run.font.size=Pt(1)
                pic=run.add_picture(io.BytesIO(blob),width=Mm(93),height=Mm(93*1634/1150))
                pic._inline.docPr.set('descr',c if i%2 else ' '.join((c,rowdata['拼音'],rowdata['释义'])))
                hashes[i,index]=sha256(blob).digest()
    doc.save(output)
    saved=Document(output)
    if len(saved.sections)!=len(saved.tables) or len(saved.tables)!=2*((len(rows)+3)//4):
        raise ValueError('Incorrect page structure')
    for i,table in enumerate(saved.tables):
        for j,cell in enumerate(table._cells):
            idx=(i//2)*4+(j ^ (i%2))
            parts=cell._tc.xpath('.//a:blip/@r:embed')
            if idx>=len(rows):
                if parts:raise ValueError('Unmirrored empty slot')
                continue
            if len(parts)!=1 or sha256(saved.part.related_parts[parts[0]].blob).digest()!=hashes[i,idx]:
                raise ValueError(f'Wrong image at page {i+1}, position {j+1}')
    print(f'{output} ({len(rows)} cards, {len(saved.tables)} page tables)')

if __name__=='__main__':
    here=Path(__file__).resolve().parent
    folder=Path(os.environ.get('HANZI_BATCH_DIR',here))
    source=Path(os.environ.get('HANZI_CSV',here.parent.parent/'100个简单汉字.csv'))
    with source.open(encoding='utf-8-sig') as stream:
        data=list(csv.DictReader(stream))
    if not data or len({r['汉字'] for r in data})!=len(data):
        raise ValueError('Empty batch or duplicate characters')
    output=Path(os.environ.get('HANZI_DOCX',folder/f'认字卡片_{len(data)}字_双面.docx'))
    build(list(enumerate(data)),folder,output)
