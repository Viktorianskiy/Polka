from pathlib import Path
import tempfile,time,zlib,os
import core,app,versions,background,studio,drops
from PySide6.QtWidgets import QApplication,QDialog,QComboBox,QSpinBox
from PySide6.QtCore import Qt,QMimeData,QUrl,QPointF,QPoint,QTimer,QItemSelectionModel
from PySide6.QtGui import QDropEvent,QDragEnterEvent
def run(w,p):
    def events():
        for _ in range(3):QApplication.processEvents()
    def wait(page):
        end=time.time()+30
        while page.job and time.time()<end:events();time.sleep(.01)
        assert not page.job
    def drop(page,files):
        mime=QMimeData();mime.setUrls([QUrl.fromLocalFile(str(x)) for x in files])
        enter=QDragEnterEvent(QPoint(12,12),Qt.CopyAction|Qt.MoveAction,mime,Qt.LeftButton,Qt.NoModifier)
        QApplication.sendEvent(page,enter);assert enter.isAccepted()
        ev=QDropEvent(QPointF(12,12),Qt.CopyAction|Qt.MoveAction,mime,Qt.LeftButton,Qt.NoModifier)
        QApplication.sendEvent(page,ev);assert ev.isAccepted() and ev.dropAction()==Qt.CopyAction
    old=studio.error;problems=[];studio.error=lambda parent,e:problems.append(str(e))
    try:
        assert len(w.nav)==5 and not w.worker
        a=p/'Sample.txt';b=p/'Sample2.txt'
        a.write_text('The river flows into the ocean.',encoding='utf8');b.write_text('The weather is fine.',encoding='utf8')
        w.switch(2);t=w.trans;events();drop(t,[a,b]);wait(t)
        assert 'river' in t.left.toPlainText() and 'weather' in t.left.toPlainText(),problems
        base=t.head;t.right.setPlainText('Первый вариант');t.flush();one=t.head
        versions.restore(w,versions.fetch(w.c,base));t.right.setPlainText('Второй вариант');t.flush()
        assert versions.fetch(w.c,t.head)['branch']==2 and versions.fetch(w.c,one)['parent']==base
        assert versions.unpack(versions.fetch(w.c,one))['right']=='Первый вариант'
        w.switch(3);pdf=w.pdf;pdf.clear()
        from pypdf import PdfWriter
        f=p/'Брошюра.pdf';writer=PdfWriter()
        for i in range(4):writer.add_blank_page(width=400+i*10,height=600)
        writer.write(str(f));events();drop(pdf,[f]);wait(pdf)
        assert len(pdf.refs)==4,problems
        original=pdf.head
        pdf.pages.setCurrentRow(0,QItemSelectionModel.ClearAndSelect);pdf.pages.item(2).setSelected(True);pdf.reorder(4)
        assert [x[1] for x in pdf.refs]==[1,3,0,2]
        alt=pdf.head;pdf.revert(False);assert pdf.head==original
        pdf.rotate();assert versions.fetch(w.c,pdf.head)['branch']==2
        f.unlink();versions.restore(w,versions.fetch(w.c,alt));assert [x[1] for x in pdf.refs]==[1,3,0,2]
        assert all(r[0].is_file() for r in pdf.refs)
        pdf.pages.setCurrentRow(0,QItemSelectionModel.ClearAndSelect);pdf.move(1)
        w.switch(4);tree=w.journal.versions;tree.projects.setCurrentIndex(tree.projects.findData(pdf.project));events()
        assert tree.tree.topLevelItem(0).childCount()>=2
        w.grab().save('branches4.png')
        for i in range(5):
            w.switch(i);events()
            def close_dialog():
                dlg=QApplication.activeModalWidget()
                if not dlg:return
                if dlg.findChild(QComboBox).currentIndex()!=i:problems.append('help')
                if i==3:dlg.grab().save('help4.png')
                dlg.reject()
            QTimer.singleShot(100,close_dialog);w.help()
        def set_interval():
            dlg=QApplication.activeModalWidget();dlg.findChild(QSpinBox).setValue(17);dlg.grab().save('settings4.png');dlg.accept()
        from unittest.mock import patch
        with patch.object(background,'command',return_value=''),patch.object(background,'install',side_effect=AssertionError):
            QTimer.singleShot(100,set_interval);w.tray.configure()
        assert int(w.settings.value('interval'))==17 and not w.worker
        w.tray.active=True;w.tray.hide();assert w.tray.timer.interval()==17*60000 and w.tray.timer.isActive()
        w.tray.open();assert not w.tray.timer.isActive() and not w.worker;w.tray.active=False
        assert not problems,problems
    finally:
        w.tray.active=False;studio.error=old
if __name__=='__main__':
    qt=QApplication([]);qt.setStyle('Fusion');qt.setWindowIcon(app.QIcon('polka.ico'))
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);core.HOME=p/'cache';w=app.Window();w.setAttribute(Qt.WA_DontShowOnScreen);w.show();qt.processEvents()
        try:run(w,p)
        finally:w.close()
    print('OK')

