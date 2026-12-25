from pathlib import Path
import tempfile,io,zipfile
import app,studio,documents as docs,language,history,core
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtCore import Qt
from pypdf import PdfReader,PdfWriter
from PIL import Image
def run(w,p):
    def events():
        for _ in range(3):QApplication.processEvents()
    def wait(page):
        import time
        while page.job:
            events();time.sleep(.01)
    def grab(i,name):
        w.switch(i);events();w.grab().save(name+'.png')
    old=studio.error
    issues=[]
    studio.error=lambda parent,e:issues.append(str(e))
    try:
        grab(0,'start3')
        assert w.home.findChildren(app.QPushButton)[0].height()>300
        t=w.trans
        t.place('Good morning! Please open the document and check the date.\nThe original files will remain on your computer.')
        w.switch(2);t.run();wait(t)
        assert 'документ' in t.right.toPlainText().lower(),issues
        grab(2,'translator3')
        assert 'привет' in language.literal('Hello world!').lower()
        assert w.stack.count()==5
        a=p/'План.docx';a.write_bytes(docs.words_file(['План работы\n\n1. Подготовить материалы.\n2. Согласовать график.\n3. Проверить документы.','Договор аренды\n\nКвартира передаётся по акту.']))
        b=p/'Иллюстрация.jpg';im=Image.new('RGB',(480,320),'#9d87ef');exif=Image.Exif();exif[315]='fixture-author';im.save(b,exif=exif)
        writer=PdfWriter();writer.add_blank_page(width=420,height=594);writer.add_metadata({'/Author':'fixture-author','/Title':'fixture-title'})
        c=p/'Черновик.pdf';writer.write(str(c))
        w.switch(3);pdf=w.pdf
        pdf.load([a,b,c]);wait(pdf)
        assert len(pdf.refs)==4,(issues,len(pdf.refs))
        pdf.pages.clearSelection();pdf.pages.setCurrentRow(1);pdf.rotate();pdf.move(-1)
        assert pdf.refs[0][2]==90
        pdf.remove();assert len(pdf.refs)==3,len(pdf.refs)
        pdf.revert(False);assert len(pdf.refs)==4
        pdf.revert(False);pdf.revert(False);pdf.pages.clearSelection();pdf.pages.setCurrentRow(0)
        for _ in range(5):pdf.thumbnail()
        pdf.preview();grab(3,'pdf3')
        data=docs.assemble(pdf.refs);reader=PdfReader(io.BytesIO(data))
        assert not reader.metadata and len(reader.pages)==4 and b'fixture-author' not in data and b'fixture-title' not in data
        out=p/'output.docx'
        docs.convert(pdf.refs[:2],'DOCX',out,lambda:False,lambda s:None)
        with zipfile.ZipFile(out) as z:assert 'docProps/core.xml' not in z.namelist()
        assert 'Договор' in core.office(out,'docx')
        for fmt in ('PNG','JPEG'):
            f=p/('image.'+fmt.lower());docs.convert(pdf.refs[2:3],fmt,f,lambda:False,lambda s:None,750)
            with Image.open(f) as im:assert not im.getexif()
        pdf.dirty=False
        grab(4,'history3');assert len(w.journal.log.rows)>=6
        w.switch(1);assert not issues,issues
    finally:
        w.pdf.dirty=False;studio.error=old
if __name__=='__main__':
    qt=QApplication([]);qt.setStyle('Fusion');qt.setWindowIcon(app.QIcon('polka.ico'))
    with tempfile.TemporaryDirectory() as t:
        p=Path(t);core.HOME=p/'cache';w=app.Window();w.setAttribute(Qt.WA_DontShowOnScreen);w.show();qt.processEvents()
        try:run(w,p)
        finally:w.close()
    print('OK')



