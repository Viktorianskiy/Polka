from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
def local(e):
    data=e.mimeData()
    return data.hasUrls() and all(u.isLocalFile() for u in data.urls())
def receive(page,e,at=None):
    if page.job or not local(e):e.ignore();return
    paths=[u.toLocalFile() for u in e.mimeData().urls()]
    if any(not Path(p).is_file() for p in paths):
        page.info.setText('Перетащите файлы, без папок.');e.ignore();return
    e.setDropAction(Qt.CopyAction);e.accept()
    if at is None:page.load(paths)
    else:page.load(paths,at)
class Pages(QListWidget):
    def __init__(self,page):
        super().__init__();self.page=page;self.setDragEnabled(True);self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDrop);self.setDefaultDropAction(Qt.MoveAction)
        self.setAutoScroll(True);self.setDropIndicatorShown(False);self.setDragDropOverwriteMode(False)
        self.mark=QFrame(self.viewport());self.mark.setStyleSheet('background:#b4a0ff;border-radius:2px');self.mark.hide()
    def startDrag(self,actions):
        if not self.page.selected():return
        mime=QMimeData();mime.setData('application/x-polka-pages',b'pages')
        d=QDrag(self);d.setMimeData(mime);d.setPixmap(self.currentItem().icon().pixmap(60,80));d.exec(Qt.MoveAction)
        self.mark.hide()
    def point(self,e):
        point=e.position().toPoint()
        item=self.itemAt(point)
        if item is None:
            for i in range(self.count()):
                box=self.visualItemRect(self.item(i))
                if box.center().y()>point.y():return i,box.top()
            return self.count(),self.visualItemRect(self.item(self.count()-1)).bottom() if self.count() else 0
        rect=self.visualItemRect(item);after=point.y()>rect.center().y()
        return self.row(item)+int(after),rect.bottom() if after else rect.top()
    def dragEnterEvent(self,e):
        if self.page.job:return e.ignore()
        if e.source() is self:e.setDropAction(Qt.MoveAction);e.accept()
        elif local(e):e.setDropAction(Qt.CopyAction);e.accept()
        else:e.ignore()
    def dragMoveEvent(self,e):
        self.dragEnterEvent(e)
        if not e.isAccepted():return
        _,y=self.point(e);self.mark.setGeometry(4,max(0,y-1),max(10,self.viewport().width()-8),4);self.mark.raise_();self.mark.show()
        pos=e.position().y();bar=self.verticalScrollBar()
        if pos<16:bar.setValue(bar.value()-1)
        elif pos>self.viewport().height()-16:bar.setValue(bar.value()+1)
    def dragLeaveEvent(self,e):self.mark.hide();e.accept()
    def dropEvent(self,e):
        self.mark.hide();slot,_=self.point(e)
        if e.source() is self:
            e.setDropAction(Qt.MoveAction);e.accept();self.page.reorder(slot)
        else:receive(self.page,e,slot)

