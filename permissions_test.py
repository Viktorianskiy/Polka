import app,core,tempfile
from pathlib import Path
from unittest.mock import patch
qt=app.QApplication([])
with tempfile.TemporaryDirectory() as t:
    p=Path(t);core.HOME=p/'cache'
    d='test'
    core.volume=app.volume=lambda r:(d,'test')
    app.devices=lambda:{d:(t,'test')}
    w=app.Window()
    try:
        w.c.execute('insert into drives values(?,?)',(d,'test'));w.c.commit()
        path=p/'original.txt'
        path.write_text('первый',encoding='utf8')
        core.scan(d,t,lambda:False,lambda *a:None)
        w.reload()
        w.warn=lambda s:(_ for _ in ()).throw(Exception(s))
        yes,no=app.QMessageBox.Yes,app.QMessageBox.No
        for edit in (True,False):
            before=path.read_bytes()
            for answers in ([no],[yes,no],[yes,yes]):
                with patch.object(app.QInputDialog,'getItem',lambda *a:(a[3][0 if edit else -1],True)),patch.object(app.QInputDialog,'getMultiLineText',lambda *a:('второй',True)),patch.object(app.QMessageBox,'question',side_effect=answers) as confirm:
                    w.access()
                    while w.worker:qt.processEvents()
                    assert confirm.call_count==len(answers)
                    if no in answers:assert path.read_bytes()==before
                    elif edit:assert path.read_text(encoding='utf8')=='второй'
                    else:assert not path.exists()
            assert before in [f.read_bytes() for f in (p/'.polka-trash').iterdir()]
    finally:w.close()
print('OK')

