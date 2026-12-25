from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from theme import button,icon
import uuid,cloud
class Quick(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('Сетевой диск');self.setFixedWidth(510)
        box=QVBoxLayout(self);box.setContentsMargins(26,24,26,22);box.setSpacing(15)
        def line(s,role='hint'):
            l=QLabel(s);l.setObjectName(role);l.setWordWrap(True);l.setTextFormat(Qt.PlainText);box.addWidget(l);return l
        line('Подключить диск','heading')
        line('Выберите сервис. Вход откроется в браузере, а после подтверждения Полка начнёт читать файлы.')
        self.provider=QComboBox()
        for i,title in enumerate(('Яндекс Диск','Google Диск')):
            self.provider.addItem(icon('cloud',('#ff9679','#82beff')[i]),title)
        self.provider.setIconSize(QSize(26,26));self.provider.setMinimumHeight(52);box.addWidget(self.provider)
        self.tip=line('');self.tip.setMinimumHeight(82)
        self.provider.currentIndexChanged.connect(self.change);self.change(0)
        line('Обновление выполняется вручную. Тексты и снимки останутся в локальном кэше после отключения сети.')
        self.submit=button('Подключиться',self.accept,True);self.submit.setMinimumHeight(44);box.addWidget(self.submit)
        bottom=QHBoxLayout();box.addLayout(bottom)
        bottom.addWidget(button('Другие подключения',lambda:self.done(2)))
        bottom.addWidget(button('Отмена',self.reject))
    def change(self,k):
        self.tip.setText(('На странице согласия будет указано rclone. Яндекс может запросить полный доступ к Диску, включая запись. Полка использует только чтение. Проверьте права перед подтверждением.',
        'На странице согласия будет указано rclone. Запрашивается только чтение. Google может ограничить вход через общий клиент rclone.')[k])
def connect(w):
    dlg=Quick(w);res=dlg.exec();k=dlg.provider.currentIndex();dlg.deleteLater()
    if res==2:return w.advanced_cloud()
    if res!=1:return
    base=cloud.PROVIDERS[k]
    for d,name in w.drives.items():
        if not d.startswith('remote-'):continue
        try:cfg=cloud.load(d)
        except Exception:continue
        if cfg.get('browser') and cfg['kind']==k and not cfg.get('session'):
            w.selected=d;w.reload();w.start([(d,'',name)]);return
    name=base;n=1
    while name in w.drives.values():
        n+=1;name=base+' '+str(n)
    d='remote-'+uuid.uuid4().hex
    cloud.save(d,dict(browser=True,kind=k))
    w.c.execute('insert into drives values(?,?)',(d,name));w.c.commit();w.selected=d;w.reload();w.start([(d,'',name)])

