from core import *
import core
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPdfWriter
from PySide6.QtCore import QDate
import tempfile
with tempfile.TemporaryDirectory() as t:
    p=Path(t);core.HOME=p/'cache'
    d=volume(p.anchor)[0]
    core.volume=lambda r:(d,'test')
    c=db()
    c.execute('insert into drives values(?,?)',(d,'Красная'));c.commit()
    (p/'read.txt').write_text('Договор аренды квартиры',encoding='cp1251')
    (p/'scan.jpg').write_bytes(page_image('Договор аренды квартиры 2025'))
    Image.open(p/'scan.jpg').save(p/'scan.pdf')
    with zipfile.ZipFile(p/'test.docx','w') as z:z.writestr('word/document.xml','<d><p><t>Договор аренды квартиры</t></p></d>')
    print(scan(d,t,lambda:False,print))
    for f in c.execute('select * from files'):print(f['name'],f['status'],zlib.decompress(f['body']).decode() if f['body'] else '')
    assert len(query(c,'найди документ который содержит договор аренда'))==4
    (p/'read.txt').unlink()
    print(scan(d,t,lambda:False,print))
    assert len(query(c,'договор'))==3
    c.close()
print('OK')

