from pathlib import Path
import tempfile,time
from unittest.mock import patch
import app,core,background,versions
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
qt=QApplication([])
def until(fn):
    deadline=time.time()+28
    while not fn() and time.time()<deadline:qt.processEvents();time.sleep(.02)
    assert fn()
with tempfile.TemporaryDirectory() as t:
    p=Path(t);root=p/'sample';root.mkdir();core.HOME=p/'private'
    f=root/'contract.txt';f.write_text('The original text of the agreement',encoding='utf8')
    c=core.db();c.execute("insert into drives values('test','Флешка')");c.commit();c.close()
    with patch.object(core,'volume',lambda x:('test','')),patch.object(core,'devices',lambda:{'test':(str(root),'')}),patch.object(app,'devices',core.devices):
        w=app.Window();w.setAttribute(Qt.WA_DontShowOnScreen);w.show();qt.processEvents()
        try:
            assert w.worker is None
            w.tray.active=True;w.tray.scan();assert not w.worker
            w.settings.setValue('interval',42);w.tray.hide();assert w.tray.timer.interval()==2520000
            w.tray.timer.start(80);until(lambda:w.worker is not None or w.settings.contains('last_scan'));until(lambda:w.worker is None)
            assert len(core.query(w.c,'original'))==1
            assert w.tray.timer.isActive() and w.tray.timer.interval()==2520000
            f.write_text('Changed agreement with a new paragraph',encoding='utf8')
            w.tray.scan();until(lambda:w.worker is None)
            rows=w.c.execute('select * from versions order by id').fetchall()
            assert len(rows)==2 and 'original' in versions.unpack(rows[0])['left'] and 'Changed' in versions.unpack(rows[1])['left']
            w.tray.open();qt.processEvents();assert not w.tray.timer.isActive() and not w.worker
            w.tray.hide();w.tray.toggle(True);assert not w.tray.timer.isActive()
            w.tray.toggle(False);assert w.tray.timer.isActive()
            print('OK schedule / idle / text snapshots / pause')
        finally:
            w.tray.active=False;w.tray.timer.stop();w.close()

