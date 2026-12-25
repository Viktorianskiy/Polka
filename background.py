from pathlib import Path
import sys,os,shutil,time,tempfile,winreg
import win32api,win32event,winerror
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
import core,cloud
from theme import button,icon
KEY=r'Software\Microsoft\Windows\CurrentVersion\Run'
NAME='PolkaArchive4'
TARGET=Path(os.environ['LOCALAPPDATA'])/'Programs'/'Polka'/'Polka4.exe'
def command():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,KEY) as key:return winreg.QueryValueEx(key,NAME)[0]
    except FileNotFoundError:return ''
def install(enable):
    if enable:
        if not getattr(sys,'frozen',False):raise ValueError('Установка доступна в собранном EXE.')
        exe=Path(sys.executable)
        if exe.resolve()!=TARGET.resolve():
            TARGET.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=TARGET.parent,delete=False) as t:tmp=Path(t.name)
            try:
                shutil.copyfile(exe,tmp)
                if TARGET.exists():
                    import filecmp
                    if not filecmp.cmp(tmp,TARGET,shallow=False):
                        if command()!=f'"{TARGET}" --tray':raise ValueError('Папка установки уже занята другим файлом.')
                        os.replace(tmp,TARGET)
                else:tmp.rename(TARGET)
            finally:tmp.unlink(missing_ok=True)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,KEY,0,winreg.KEY_SET_VALUE) as k:
        if enable:winreg.SetValueEx(k,NAME,0,winreg.REG_SZ,f'"{TARGET}" --tray')
        elif command():winreg.DeleteValue(k,NAME)
def single(app):
    app.mutex=win32event.CreateMutex(None,False,r'Local\PolkaArchive4.Instance')
    other=win32api.GetLastError()==winerror.ERROR_ALREADY_EXISTS
    app.signal=win32event.CreateEvent(None,False,False,r'Local\PolkaArchive4.Show')
    if other and '--tray' not in sys.argv:win32event.SetEvent(app.signal)
    return not other
def allowed(d):
    try:
        data=cloud.load(d)
        return data['kind']==3 or bool(data.get('access') and (data.get('expires',0)>time.time()+100 or data.get('session') or data.get('refresh')))
    except Exception:return False
class Tray(QObject):
    def __init__(self,w,enable=True):
        super().__init__(w);self.w=w;self.s=w.settings;self.exiting=False;self.auto=False
        self.active=enable and QSystemTrayIcon.isSystemTrayAvailable()
        self.icon=QSystemTrayIcon(QApplication.windowIcon(),w);self.icon.setToolTip('Полка · Локальный каталог')
        self.menu=QMenu(w);self.menu.addAction('Открыть Полку',self.open)
        self.menu.addAction('Сканировать сейчас',lambda:self.scan(True))
        self.pause=self.menu.addAction('Приостановить автообновление');self.pause.setCheckable(True);self.pause.setChecked(not self.enabled())
        self.pause.triggered.connect(self.toggle)
        self.cancel=self.menu.addAction('Остановить сканирование',self.stop);self.cancel.setEnabled(False)
        self.menu.addAction('Фон и автозагрузка…',self.configure)
        self.menu.addSeparator();self.menu.addAction('Выйти из Полки',self.quit)
        self.icon.setContextMenu(self.menu);self.icon.activated.connect(lambda reason:self.open() if reason in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick) else None)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.scan)
        if self.active:
            self.icon.show();QApplication.instance().setQuitOnLastWindowClosed(False)
            self.ping=QTimer(self);self.ping.timeout.connect(self.wakeup);self.ping.start(500)
    def wakeup(self):
        app=QApplication.instance()
        if hasattr(app,'signal') and win32event.WaitForSingleObject(app.signal,0)==win32event.WAIT_OBJECT_0:self.open()
    def enabled(self):return int(self.s.value('auto',1))==1
    def toggle(self,paused):
        self.s.setValue('auto',int(not paused));self.s.sync()
        if paused and self.auto:self.stop()
        self.schedule()
    def schedule(self,first=False):
        self.timer.stop()
        if self.active and not self.exiting and not self.w.isVisible() and self.enabled() and not self.w.worker:
            self.timer.start(60000 if first else int(self.s.value('interval',30))*60000)
    def hide(self):
        self.w.trans.flush();self.w.hide();self.schedule()
    def open(self):
        if self.exiting:return
        self.timer.stop()
        if self.auto and self.w.worker:self.stop()
        if self.w.isMinimized():self.w.showNormal()
        else:self.w.show()
        self.w.raise_();self.w.activateWindow()
    def stop(self):
        if self.w.worker:self.w.worker.requestInterruption()
    def scan(self,manual=False):
        if self.exiting or self.w.worker or self.w.updater.installing:return
        if not manual and (not self.enabled() or self.w.isVisible()):return
        live=core.devices();jobs=[]
        for d,name in self.w.drives.items():
            if d in live:jobs.append((d,live[d][0],name))
            elif d.startswith('remote-') and int(self.s.value('network',0)) and allowed(d):jobs.append((d,'',name))
        pending=self.w.c.execute("select 1 from files where (body is not null or note<>'' or kind='Документы') and id not in (select fid from vectors) limit 1").fetchone()
        if not jobs and not pending:
            if manual:self.icon.showMessage('Полка','Нет доступных источников. Добавьте носители во вкладке «Поиск».')
            return self.schedule()
        self.auto=not manual
        self.w.start(jobs,silent=True)
    def started(self):
        self.cancel.setEnabled(True);self.timer.stop();self.icon.setToolTip('Полка · Чтение и анализ')
    def finished(self,result):
        self.auto=False;self.cancel.setEnabled(False)
        self.s.setValue('last_scan',QDateTime.currentDateTime().toString('dd.MM.yyyy HH:mm')+'   '+result[:135])
        self.icon.setToolTip('Полка · '+result[:100]);self.schedule()
    def quit(self):
        self.exiting=True;self.timer.stop();self.w.close()
    def configure(self):
        dlg=QDialog(self.w);dlg.setWindowTitle('Полка · Фоновая работа');dlg.setFixedWidth(595);v=QVBoxLayout(dlg);v.setContentsMargins(23,23,23,23);v.setSpacing(14)
        def note(text):
            l=QLabel(text);l.setWordWrap(True);l.setTextFormat(Qt.PlainText);l.setObjectName('hint');v.addWidget(l)
        def check(title,on):
            cb=QCheckBox(title);cb.setChecked(on);v.addWidget(cb);return cb
        title=QLabel('Фон и автозагрузка');title.setObjectName('heading');v.addWidget(title)
        auto=check('Обновлять каталог, пока окно скрыто в трее',self.enabled())
        interval=QSpinBox();interval.setRange(5,1440);interval.setSuffix(' мин');interval.setPrefix('Интервал    ');interval.setValue(int(self.s.value('interval',30)));v.addWidget(interval)
        presets=QHBoxLayout();v.addLayout(presets)
        for n,t in ((5,'5 мин'),(15,'15 мин'),(30,'30 мин'),(60,'1 час'),(360,'6 часов'),(1440,'Сутки')):
            presets.addWidget(button(t,lambda checked=False,value=n:interval.setValue(value)))
        net=check('Включать подключённые сетевые папки и облака',bool(int(self.s.value('network',0))))
        note('Программа проверяет только добавленные диски. Открытие окна останавливает фоновый обход. В открытом окне используйте «Обновить индекс».')
        startup=check('Установить Полку и запускать в трее при входе в Windows',bool(command()))
        note('Установка для текущего пользователя без прав администратора. Отключение автозагрузки оставит программу и кэш на диске.\n'+str(TARGET))
        note('Последний результат   ·   '+str(self.s.value('last_scan','ещё нет')))
        note('История содержит тексты и копии PDF без шифрования. Папка кэша   ·   '+str(core.HOME))
        v.addWidget(button('Открыть папку кэша',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(core.HOME)))))
        line=QHBoxLayout();v.addLayout(line);line.addWidget(button('Отмена',dlg.reject));line.addWidget(button('Применить',dlg.accept,True))
        if dlg.exec():
            try:
                if startup.isChecked()!=bool(command()):install(startup.isChecked())
            except Exception as e:QMessageBox.warning(self.w,'Автозагрузка',str(e));return
            self.s.setValue('interval',interval.value());self.s.setValue('network',int(net.isChecked()));self.pause.setChecked(not auto.isChecked());self.toggle(not auto.isChecked())

