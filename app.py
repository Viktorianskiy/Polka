from core import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
import shutil,tempfile,uuid
from theme import *
import updates
import studio,history,documents,background,guide
import brain,cloud,core,json
def label(s,role=''):
    l=QLabel(s);l.setTextFormat(Qt.PlainText);l.setObjectName(role);return l
def row(layout,*widgets):
    r=QHBoxLayout();layout.addLayout(r)
    for w in widgets:r.addWidget(w)
def box(parent,margin=14):
    b=QVBoxLayout(parent);b.setContentsMargins(margin,margin,margin,margin);b.setSpacing(10);return b
def size(n):
    for unit in ('Б','КБ','МБ','ГБ','ТБ'):
        if n<1024:return f'{n:.0f} {unit}' if unit=='Б' else f'{n:.1f} {unit}'
        n/=1024
    return '> 1 ПБ'
class Worker(QThread):
    progress=Signal(str)
    def __init__(self,jobs,silent=False):
        super().__init__();self.jobs=jobs;self.result='';self.silent=silent
    def run(self):
        ctypes.windll.ole32.CoInitializeEx(None,0)
        try:
            for d,root,name in self.jobs:
                if self.isInterruptionRequested():break
                try:
                    n,e=cloud.sync(d,self.isInterruptionRequested,self.progress.emit,self.silent) if d.startswith("remote-") else scan(d,root,self.isInterruptionRequested,lambda n,e,p:self.progress.emit(f'{name}   ·   {n:,} файлов   ·   ошибок {e}   ·   '+p[-58:]))
                    self.result+=f'{name} — {n:,} файлов, ошибок {e}.  '
                except Exception as ex:self.result+=name+' — '+str(ex)+'  '
            if not self.isInterruptionRequested():
                try:
                    brain.build(self.isInterruptionRequested,self.progress.emit)
                    if not self.result:self.result='Нейроиндекс готов. Поиск работает без интернета.'
                except Exception as ex:self.result+='Ошибка нейроиндекса. '+str(ex)[:150]
            if self.isInterruptionRequested():self.result='Остановлено. '+self.result
        finally:ctypes.windll.ole32.CoUninitialize()
class Window(QMainWindow):
    def __init__(self,resident=False):
        super().__init__();self.setWindowTitle('Полка 4.1   /   Документы');self.resize(1390,900)
        self.c=db();self.settings=QSettings(str(core.HOME/'style.ini'),QSettings.IniFormat);self.live={};self.worker=None;self.selected='';self.f=None;self.offset=0
        shell=QWidget();self.setCentralWidget(shell);base=QHBoxLayout(shell);base.setContentsMargins(0,0,0,0);base.setSpacing(0)
        rail=QFrame();rail.setObjectName('rail');rail.setFixedWidth(230);base.addWidget(rail);left=box(rail,16)
        logo=label('');logo.setPixmap(QApplication.windowIcon().pixmap(38,38));logo.setFixedWidth(43);row(left,logo,label('Полка','brand'));left.addSpacing(20)
        self.add=button('Выбрать диски',self.choose,True);left.addWidget(self.add)
        self.cloud=button('Сетевой диск',self.connect_cloud);self.cloud.setIcon(icon('cloud'));left.addWidget(self.cloud)
        self.rescan=button('Обновить индекс',self.update_index);left.addWidget(self.rescan)
        left.addSpacing(12);left.addWidget(label('  НОСИТЕЛИ','section'))
        self.list=QListWidget();self.list.currentItemChanged.connect(self.pick);left.addWidget(self.list,1)
        self.rename=button('Название носителя',self.rename_drive);left.addWidget(self.rename);self.detach=button('Отключить источник',self.disconnect);left.addWidget(self.detach)
        left.addSpacing(6);self.cache=label('','hint');left.addWidget(self.cache)
        prefs=button('Оформление',self.customize);prefs.setIcon(icon('sliders'));left.addWidget(prefs)
        left.addWidget(button('Как пользоваться',self.help))
        main=QWidget();base.addWidget(main,1);m=box(main,20)
        self.head=label('Все файлы','heading');self.count=label('','hint')
        top=QHBoxLayout();m.addLayout(top);top.addWidget(self.head);top.addSpacing(9);top.addWidget(self.count);top.addStretch();top.addWidget(label('●   Только чтение','badge'));m.addSpacing(5)
        self.search=QLineEdit();self.search.setPlaceholderText('Поиск по тексту, описанию или пути  ·  например, договор аренды 2024');self.search.setClearButtonEnabled(True);self.search.setMinimumHeight(44)
        self.search.setObjectName('search');self.search.addAction(icon('search'),QLineEdit.LeadingPosition);self.search.setPlaceholderText('  Поиск по тексту, описанию или пути   ·   Ctrl + F');self.mode=QComboBox();self.mode.addItems(['По смыслу','По словам']);self.mode.setMinimumHeight(52);self.mode.setItemIcon(0,icon('ai'));self.mode.currentIndexChanged.connect(self.search_mode)
        self.search.setPlaceholderText('  Опишите документ своими словами…    Ctrl + F');self.searchBar=QWidget();bar=box(self.searchBar,0);row(bar,self.search,self.mode);m.addWidget(self.searchBar);self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda:self.delay.start(500));self.search.returnPressed.connect(self.refresh)
        QShortcut(QKeySequence.Find,self,activated=lambda:self.switch(1))
        self.year=QComboBox();self.topic=QComboBox()
        for w in (self.year,self.topic):w.currentIndexChanged.connect(self.refresh)
        self.period=QCheckBox('Период');self.a=QDateTimeEdit(QDateTime(QDate.currentDate().addYears(-1),QTime(0,0)));self.b=QDateTimeEdit(QDateTime(QDate.currentDate(),QTime(23,59)))
        for w in (self.a,self.b):
            w.setCalendarPopup(True);w.setDisplayFormat('dd.MM.yyyy HH:mm');w.setEnabled(False);self.period.toggled.connect(w.setEnabled);w.dateTimeChanged.connect(self.refresh)
        self.period.toggled.connect(self.refresh)
        self.filters=QWidget();filters=box(self.filters,0);row(filters,self.year,self.topic,self.period,self.a,self.b,button('Сбросить',self.reset));m.addWidget(self.filters)
        self.cover=Cover(self.choose);m.addWidget(self.cover,1);sp=self.sp=QSplitter();m.addWidget(sp,1);sp.setHandleWidth(14)
        results=QWidget();r=box(results,0);sp.addWidget(results)
        self.table=QTableWidget(0,4);t=self.table;t.setHorizontalHeaderLabels(['Файл','Изменён ↓','Тема','Носитель']);t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(54);t.setAlternatingRowColors(True);t.setIconSize(QSize(20,20));t.setWordWrap(False);t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter);t.setShowGrid(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.setSelectionBehavior(QAbstractItemView.SelectRows);t.setSelectionMode(QAbstractItemView.SingleSelection)
        h=t.horizontalHeader();h.setSectionResizeMode(0,QHeaderView.Stretch);h.setMinimumSectionSize(85);t.setColumnWidth(1,138);t.setColumnWidth(2,118);t.setColumnWidth(3,110)
        t.currentCellChanged.connect(self.show_file);r.addWidget(t)
        self.back=button('← Назад',lambda:self.turn(-1));self.next=button('Далее →',lambda:self.turn(1));self.page=label('','hint');row(r,self.back,self.page,self.next)
        self.panel=QFrame();self.panel.setObjectName('panel');sp.addWidget(self.panel);v=box(self.panel,15);sp.setSizes([650,375]);sp.setChildrenCollapsible(False)
        self.title=label('','title');self.info=label('','hint')
        for w in (self.title,self.info):w.setWordWrap(True);w.setTextInteractionFlags(Qt.TextSelectableByMouse);v.addWidget(w)
        self.tabs=QTabWidget();v.addWidget(self.tabs,1)
        self.reader=QPlainTextEdit();self.reader.setReadOnly(True);self.tabs.addTab(self.reader,'Текст')
        self.image=label('');self.image.setAlignment(Qt.AlignCenter);area=QScrollArea();area.setWidget(self.image);area.setWidgetResizable(True);self.tabs.addTab(area,'Снимок')
        self.find=QLineEdit();self.find.setPlaceholderText('Найти внутри текста  ·  Enter');self.find.returnPressed.connect(self.find_in);v.addWidget(self.find)
        row(v,button('Описание',self.note),button('Сохранить PDF',self.export,True))
        row(v,button('Копировать путь',self.copy),button('Доступ…',self.access))
        self.status=label('','hint');self.status.setWordWrap(True);self.stop=button('Остановить',lambda:self.worker.requestInterruption());self.stop.hide();row(m,self.status,self.stop)
        self.apply_style();self.timer=QTimer(self);self.timer.timeout.connect(self.detect);self.timer.start(12000);self.reload()
        self.status.setText('Файлы остаются на своих местах. Кэш хранится только на этом компьютере.' if not self.drives else 'Поиск работает и с отключёнными дисками.')
        self.tray=background.Tray(self,resident)
        studio.setup(self)
        self.updater=updates.Updates(self,resident)
    def switch(self,i):
        studio.switch(self,i)
    def search_mode(self):
        self.search.setPlaceholderText('  Опишите документ своими словами…    Ctrl + F' if not self.mode.currentIndex() else '  Точные слова, имя или путь    Ctrl + F')
        self.refresh()
    def apply_style(self):
        val=self.settings.value
        css=STYLE.replace('ARROW',Path(__file__).with_name('arrow.svg').as_posix()).replace('CHECK',Path(__file__).with_name('check.svg').as_posix())
        theme=int(val('theme',0));accent=int(val('accent',0))
        color=['#b4a0ff','#80e4c2','#87c9ff','#ffbf86','#ffa8c6'][accent]
        if theme==1:
            for a,b in zip(['#13141c','#191a25','#191b26','#1b1d29','#14151e','#20222f','#222431','#1c1e2a'],['#0b1720','#10222e','#10202b','#122532','#0b1924','#19303e','#19313e','#122532']):css=css.replace(a,b)
        if theme==2:
            for a,b in zip(['#13141c','#191a25','#191b26','#1b1d29','#14151e','#20222f','#222431','#1c1e2a'],['#161616','#1e1e1e','#1c1c1c','#202020','#131313','#292929','#262626','#212121']):css=css.replace(a,b)
        for old in ['#b4a0ff','#baa6ff','#b7a2ff','#c3b3ff','#a690fa']:css=css.replace(old,color)
        shade=QColor(color).darker(318).name()
        css=css.replace('#343052',shade).replace('#383159',shade).replace('#d4caff',color).replace('#c9baff',QColor(color).lighter(112).name())
        QApplication.instance().setStyleSheet(css)
        self.reader.setStyleSheet('font-size:'+str(int(val('font',11)))+'pt')
        self.table.verticalHeader().setDefaultSectionSize([40,54,68][int(val('density',1))])
        self.sp.setSizes([650,375] if int(val('width',0))==0 else [505,520])
    def customize(self):
        dlg=QDialog(self);dlg.setWindowTitle('Оформление');dlg.setMinimumWidth(420);v=box(dlg,22)
        v.addWidget(label('Оформление','heading'));widgets={}
        for key,title,items,default in [('theme','Тема',['Сумерки','Глубокий океан','Графит'],0),('accent','Акцент',['Лаванда','Мята','Небо','Персик','Роза'],0),('density','Строки файлов',['Компактные','Обычные','Свободные'],1),('width','Область чтения',['Стандартная','Широкая'],0)]:
            cb=QComboBox();cb.addItems(items);cb.setCurrentIndex(int(self.settings.value(key,default)));widgets[key]=cb;row(v,label(title),cb)
        font=QSpinBox();font.setRange(9,24);font.setValue(int(self.settings.value('font',11)));font.setSuffix(' пт');row(v,label('Текст документа'),font)
        row(v,button('Отмена',dlg.reject),button('Применить',dlg.accept,True))
        if dlg.exec():
            for key,cb in widgets.items():self.settings.setValue(key,cb.currentIndex())
            self.settings.setValue('font',font.value());self.settings.sync();self.apply_style()
    def connect_cloud(self):
        import quick
        quick.connect(self)
    def advanced_cloud(self):
        dlg=QDialog(self);dlg.setWindowTitle('Облако и сеть');dlg.setMinimumWidth(520);v=box(dlg,22)
        v.addWidget(label('Новый источник','heading'))
        provider=QComboBox();provider.addItems(cloud.PROVIDERS);v.addWidget(provider)
        def field(hint,secret=False):
            e=QLineEdit();e.setPlaceholderText(hint);v.addWidget(e)
            if secret:e.setEchoMode(QLineEdit.Password)
            return e
        name=field('Название в каталоге');client=field('Client ID');secret=field('Client secret',True);token=field('Или готовый OAuth-токен только для чтения',True)
        bucket=field('Имя бакета без gs://');folder=field('Сетевой путь или папка синхронизации')
        def choose_folder():
            path=QFileDialog.getExistingDirectory(dlg,'Папка в Проводнике')
            if path:folder.setText(path)
        browse=button('Выбрать папку…',choose_folder);v.addWidget(browse)
        def import_json():
            path,_=QFileDialog.getOpenFileName(dlg,'OAuth для компьютера','','JSON (*.json)')
            if not path:return
            try:
                cfg=json.loads(Path(path).read_text('utf8'))['installed'];client.setText(cfg['client_id']);secret.setText(cfg['client_secret'])
            except Exception:self.warn('Нужен JSON клиента Google типа Desktop app.')
        imp=button('Загрузить JSON клиента Google',import_json);v.addWidget(imp)
        tip=label('','hint');tip.setWordWrap(True);v.addWidget(tip)
        def change(k):
            for e in [client,secret,token,bucket,folder]:e.clear()
            for e in [secret,imp]:e.setVisible(k in (1,2))
            client.setVisible(k!=3);token.setVisible(k==0);bucket.setVisible(k==2);folder.setVisible(k==3);browse.setVisible(k==3)
            tip.setText(['Яндекс OAuth · право cloud_api:disk.read. Адрес возврата http://127.0.0.1:48768/ . Для входа можно также вставить готовый токен.','Включите Drive API. Выберите JSON клиента Desktop app. Вход откроется в браузере.','Используйте OAuth-клиент Desktop app с доступом на чтение бакета.','Подойдёт папка сетевого диска или локальная копия облака. Используются права текущего пользователя Windows.'][k]+'\n\nПри обновлении будут прочитаны доступные файлы. Сжатый текст и снимки останутся на этом ПК.')
        provider.currentIndexChanged.connect(change);change(0)
        row(v,button('Отмена',dlg.reject),button('Подключить и прочитать',dlg.accept,True))
        if not dlg.exec():return
        k=provider.currentIndex();cfg=dict(kind=k,client=client.text().strip(),secret=secret.text().strip(),bucket=bucket.text().strip(),folder=folder.text().strip())
        if k==3 and not Path(cfg['folder']).is_absolute():return self.warn('Выберите папку.')
        if k==2 and not re.fullmatch('[a-z0-9][a-z0-9._-]{1,220}',cfg['bucket']):return self.warn('Проверьте имя бакета.')
        if k==0 and token.text().strip():cfg.update(access=token.text().strip(),expires=1e12)
        elif k!=3 and (not cfg['client'] or (k and not cfg['secret'])):return self.warn('Укажите данные OAuth или выберите сетевую папку.')
        d='remote-'+uuid.uuid4().hex;n=name.text().strip()[:40] or cloud.PROVIDERS[k]
        cloud.save(d,cfg)
        self.c.execute('insert into drives values(?,?)',(d,n));self.c.commit();self.selected=d;self.reload();self.start([(d,'',n)])
    def disconnect(self):
        d=self.selected
        if not d or not d.startswith('remote-'):return
        if QMessageBox.question(self,'Отключить источник','Убрать подключение и сохранённые данные этого источника из каталога? Файлы на диске останутся.',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        if QMessageBox.question(self,'Подтверждение','Удалить локальный индекс и описания для «'+self.drives[d]+'»?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        with self.c:
            self.c.execute('delete from idx where rowid in (select id from files where d=?)',(d,));self.c.execute('delete from files where d=?',(d,));self.c.execute('delete from drives where id=?',(d,));self.c.execute('delete from journal where drive=?',(d,));self.c.execute('delete from versions where drive=?',(d,))
        (core.HOME/(d+'.dat')).unlink(missing_ok=True);self.selected='';self.reload()
    def help(self):guide.show(self)
    def detect(self):
        if self.worker or not self.isVisible():return
        if devices()!=self.live:self.reload()
    def reload(self):
        self.live=devices();self.drives=dict(self.c.execute('select id,name from drives order by name'))
        qty=dict(self.c.execute('select d,count(*) from files group by d'))
        empty=not self.drives
        self.cover.setVisible(empty);self.sp.setVisible(not empty);self.filters.setVisible(not empty);self.searchBar.setVisible(not empty)
        self.rename.setVisible(not empty);self.rescan.setVisible(not empty)
        self.count.setText(f'{sum(qty.values()):,} в каталоге' if not empty else '')
        self.cache.setText('Кэш на ПК   ·   '+size(sum(p.stat().st_size for p in [*core.HOME.glob('catalog*'),*(core.HOME/'pages').glob('*.pdf')] if p.exists())))
        l=self.list;l.blockSignals(True);l.clear();l.addItem(QListWidgetItem(icon('grid'),'  Все носители'));l.setIconSize(QSize(20,20));pos=0
        for i,(d,n) in enumerate(self.drives.items(),1):
            s='сетевой кэш' if d.startswith('remote-') else self.live[d][0][:2] if d in self.live else 'отключён'
            l.addItem(f'{n}\n{s}   ·   {qty.get(d,0):,}')
            l.item(i).setIcon(icon('drive','#7ce2c0' if d in self.live else '#9c9eb8'));l.item(i).setData(Qt.UserRole,d);l.item(i).setToolTip(n)
            if d==self.selected:pos=i
        l.setCurrentRow(pos);l.blockSignals(False)
        for w,name,col in [(self.year,'Все годы','substr(dt,1,4)'),(self.topic,'Все темы','topic')]:
            old=w.currentText();w.blockSignals(True);w.clear();w.addItem(name,'')
            for val, in self.c.execute(f'select distinct {col} from files order by 1 desc'):w.addItem(val,val)
            w.setCurrentText(old);w.blockSignals(False)
        self.pick(l.currentItem())
    def pick(self,item,*_):
        self.selected=item.data(Qt.UserRole) if item else ''
        self.detach.setVisible(bool(self.selected and self.selected.startswith('remote-')));self.head.setText(self.drives.get(self.selected,'Все файлы' if self.drives else 'Моя библиотека'));self.refresh()
    def reset(self):
        self.year.setCurrentIndex(0);self.topic.setCurrentIndex(0);self.period.setChecked(False);self.search.clear();self.list.setCurrentRow(0);self.refresh()
    def refresh(self,*_):
        self.delay.stop();self.offset=0;self.turn(0)
    def turn(self,step):
        self.offset=max(0,self.offset+200*step)
        a,b=[w.dateTime().toString('yyyy-MM-dd HH:mm') for w in (self.a,self.b)]
        smart=bool(self.search.text().strip() and self.mode.currentIndex()==0)
        self.table.horizontalHeaderItem(1).setText('Изменён' if smart else 'Изменён ↓')
        try:rows=(brain.rank if smart else query)(self.c,self.search.text(),self.selected,self.year.currentData(),self.topic.currentData(),a if self.period.isChecked() else '',b+':59' if self.period.isChecked() else '',201,self.offset)
        except Exception as ex:
            self.status.setText('Ошибка поиска. '+str(ex)[:140]);rows=[]
        if smart and not self.worker and rows:self.status.setText('По смыслу   ·   ближайшие совпадения сверху. Для строгого поиска выберите «По словам».')
        self.rows=rows[:200];t=self.table;t.blockSignals(True);t.setRowCount(0);t.setRowCount(len(self.rows))
        for i,f in enumerate(self.rows):
            for j,s in enumerate((f['name'],f['dt'][:16],f['topic'],f['drive'])):
                item=QTableWidgetItem(s)
                if j==0:
                    photo=f['kind']=='Изображения'
                    item.setIcon(icon('photo' if photo else 'doc','#70deba' if photo else '#ff928d' if s.lower().endswith('.pdf') else '#a8afff'))
                    item.setFont(QFont('Segoe UI',10,QFont.DemiBold))
                else:item.setForeground(QColor('#b0b4ce' if j!=2 else '#c6b6ff'))
                item.setToolTip(f['path']+'\n'+f['status']);t.setItem(i,j,item)
        t.blockSignals(False);self.back.setEnabled(self.offset>0);self.next.setEnabled(len(rows)>200)
        self.page.setText(f'{self.offset+1} – {self.offset+len(self.rows)}' if rows else 'Нет совпадений')
        if rows:t.setCurrentCell(0,0)
        else:self.show_file(-1)
    def show_file(self,i,*_):
        self.f=None;self.image.clear();self.reader.clear();self.find.clear()
        if i<0:
            self.title.setText('Здесь появится документ');self.info.setText('Добавьте носитель или измените условия поиска.');self.panel.setEnabled(False);return
        self.panel.setEnabled(True);f=self.f=self.c.execute('select * from files where id=?',(self.rows[i]['id'],)).fetchone()
        if not f:return
        self.title.setText(f['name'][:120]);d=f['d'];self.path=str(Path(self.live[d][0])/f['path']) if d in self.live else f['path']
        info=self.drives[d]+('   ·   сетевой кэш' if d.startswith('remote-') else '   ·   подключён' if d in self.live else '   ·   отключён, показан кэш')+'\n'+self.path+'\n'+f['dt']+'   ·   '+size(f['size'])+'   ·   '+f['status']
        if f['note']:info+='\n'+f['note'][:130]
        self.info.setText(info);self.info.setToolTip(info)
        self.reader.setPlainText(zlib.decompress(f['body']).decode() if f['body'] else 'Текста в кэше нет.')
        if f['preview']:
            pix=QPixmap();pix.loadFromData(f['preview']);self.image.setPixmap(pix.scaledToWidth(420,Qt.SmoothTransformation))
        else:self.image.setText('Нет снимка')
        self.tabs.setCurrentIndex(1 if not f['body'] and f['preview'] else 0)
    def find_in(self):
        self.tabs.setCurrentIndex(0)
        if not self.reader.find(self.find.text()):
            self.reader.moveCursor(QTextCursor.Start);self.reader.find(self.find.text())
    def copy(self):
        if self.f:QApplication.clipboard().setText(self.path);self.status.setText('Путь скопирован')

    def warn(self,s):QMessageBox.warning(self,'Полка',str(s))
    def choose(self):
        live=devices();dlg=QDialog(self);dlg.setWindowTitle('Добавить носители');v=box(dlg);dlg.resize(560,330)
        v.addWidget(label('Какие диски прочитать?','heading'));v.addWidget(label('Отметьте нужные и задайте названия, например «Синяя флешка».','hint'))
        items=[]
        for d,(root,n) in live.items():
            cb=QCheckBox(root+'   '+(n or 'Локальный том'));name=QLineEdit(self.drives.get(d,n or 'Диск '+root[0]));name.setMaxLength(40)
            row(v,cb,name);items.append((cb,d,root,name))
        v.addStretch();v.addWidget(label('Текст и снимки останутся в локальном кэше после отключения.','hint'))
        row(v,button('Отмена',dlg.reject),button('Сканировать выбранные',dlg.accept,True))
        if dlg.exec():
            jobs=[(d,r,n.text().strip() or 'Диск '+r[0]) for cb,d,r,n in items if cb.isChecked()]
            for d,_,n in jobs:self.c.execute('insert or replace into drives values(?,?)',(d,n))
            self.c.commit();self.reload()
            if jobs:self.start(jobs)
    def rename_drive(self):
        if not self.selected:return self.warn('Сначала выберите носитель слева.')
        n,ok=QInputDialog.getText(self,'Название в каталоге','Название',text=self.drives[self.selected])
        if ok and n.strip():
            self.c.execute('update drives set name=? where id=?',(n.strip()[:40],self.selected));self.c.commit();self.reload()
    def update_index(self):
        self.live=devices()
        jobs=[(d,self.live[d][0],n) for d,n in self.drives.items() if d in self.live and (not self.selected or self.selected==d)]
        if self.selected and self.selected.startswith('remote-'):jobs=[(self.selected,'',self.drives[self.selected])]
        if jobs:self.start(jobs)
        elif not self.drives:self.choose()
        else:self.warn('Подключите нужный носитель.')
    def progress(self,msg):
        if re.fullmatch(r'http://127\.0\.0\.1:53682/auth\?[a-zA-Z0-9_=&%.-]+',msg):
            self.status.setTextFormat(Qt.RichText);self.status.setOpenExternalLinks(True)
            self.status.setText('Подтвердите доступ в браузере.   <a style="color:#b4a0ff" href="'+msg.replace('&','&amp;')+'">Открыть страницу входа</a>')
        else:
            self.status.setTextFormat(Qt.PlainText);self.status.setOpenExternalLinks(False);self.status.setText(msg)
    def start(self,jobs,silent=False):
        if self.worker:return
        self.tray.started()
        self.worker=Worker(jobs,silent);self.worker.progress.connect(self.progress);self.worker.finished.connect(self.done)
        for w in (self.add,self.rename,self.rescan,self.cloud,self.detach):w.setEnabled(False)
        self.stop.show();self.status.setText('Чтение файлов…');self.worker.start()
    def done(self):
        result=self.worker.result;self.progress(result);self.worker.deleteLater();self.worker=None;self.stop.hide();self.tray.finished(result)
        for w in (self.add,self.rename,self.rescan,self.cloud,self.detach):w.setEnabled(True)
        self.reload()
    def closeEvent(self,event):
        if self.updater.installing:
            self.tray.exiting=False;event.ignore();return
        if self.tray.exiting and self.updater.task:
            event.ignore();QTimer.singleShot(500,self.close);return
        if self.tray.active and not self.tray.exiting:
            self.tray.hide();event.ignore();return
        self.trans.flush()
        if any(page.job for page in self.areas):
            for page in self.areas:
                if page.job:page.job.requestInterruption()
            event.ignore();QTimer.singleShot(400,self.close);return
        if self.worker:
            self.worker.requestInterruption();self.worker.finished.connect(self.close);event.ignore()
        else:
            self.pdf.thumb.stop();self.pdf.timer.stop();self.pdf.tmp.cleanup();self.c.close();event.accept()
            if self.tray.active:
                self.tray.icon.hide();QApplication.instance().quit()
    def note(self):
        if self.worker:return self.warn('Дождитесь завершения сканирования.')
        f=self.f
        s,ok=QInputDialog.getMultiLineText(self,'Описание в каталоге','Добавьте слова, по которым будете искать файл',f['note'])
        if ok:
            with self.c:
                self.c.execute('update files set note=? where id=?',(s,f['id']));index(self.c,f['id'])
            self.refresh();self.start([])
    def export(self):
        f=self.f
        if not f['body'] and not f['preview']:return self.warn('Нет текста или изображения для экспорта.')
        path,_=QFileDialog.getSaveFileName(self,'Новый PDF',str(Path.home()/'Documents'/(Path(f['name']).stem+' — копия.pdf')),'PDF (*.pdf)')
        if not path:return
        try:
            if not path.lower().endswith('.pdf'):path+='.pdf'
            data=QByteArray();buf=QBuffer(data);buf.open(QIODevice.WriteOnly);writer=QPdfWriter(buf);writer.setResolution(96);writer.setPageSize(QPageSize(QPageSize.A4))
            writer.setPageMargins(QMarginsF(16,16,16,16))
            doc=QTextDocument();doc.setDefaultFont(QFont('Segoe UI',11))
            if f['body']:doc.setPlainText(zlib.decompress(f['body']).decode())
            else:
                img=QImage.fromData(f['preview']);QTextCursor(doc).insertImage(img.scaledToWidth(600,Qt.SmoothTransformation))
            doc.print_(writer);del writer;buf.close()
            if not bytes(data).startswith(b'%PDF'):raise ValueError('Не удалось создать PDF')
            documents.write_new(path,documents.strip_pdf(bytes(data)))
            history.log(self.c,'Экспорт PDF',f['path'],f['dt']+'   ·   '+size(f['size']),path,f['d'])
            self.status.setText('Сохранено   ·   '+path)
        except FileExistsError:self.warn('Выберите новое имя. Перезапись запрещена.')
        except Exception as ex:self.warn(ex)
    def access(self):
        if self.worker:return self.warn('Сначала остановите сканирование.')
        f=self.f;d=f['d'];live=devices()
        if d.startswith('remote-'):return self.warn('Сетевые источники доступны только для чтения.')
        if d not in live:return self.warn('Подключите носитель «'+self.drives[d]+'».')
        root=live[d][0];p=Path(root)/f['path']
        options=['Убрать в .polka-trash на этом диске']
        if p.suffix[1:].lower() in PLAIN and f['size']<=2000000:options.insert(0,'Изменить текст с резервной копией')
        action,ok=QInputDialog.getItem(self,'Разовый доступ',str(p),options,0,False)
        if not ok:return
        def confirm(step,text):
            return QMessageBox.question(self,f'Подтверждение {step} из 2',text+'\n\n'+str(p),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
        def verify():
            if volume(root)[0]!=d or p.resolve()!=p or p.stat().st_mtime_ns!=f['stamp'] or p.stat().st_size!=f['size']:raise ValueError('Файл или носитель изменился. Обновите индекс.')
        if not confirm(1,'Разрешить действие «'+action+'» для одного файла?'):return
        try:
            verify();edit=action.startswith('Изменить')
            if edit:
                raw=p.read_bytes();s,enc=decode(raw)
                if enc=='utf-16' or s.encode(enc)!=raw or '\x00' in s:raise ValueError('Редактирование этой кодировки недоступно.')
                new,ok=QInputDialog.getMultiLineText(self,'Изменение оригинала',p.name,s)
                if not ok:return
                data=new.replace('\n','\r\n').encode(enc) if '\r\n' in s else new.encode(enc)
                if data==raw:return
            backup=Path(root)/'.polka-trash'/(uuid.uuid4().hex+'_'+p.name)
            if not confirm(2,('Записать новый текст? Исходная версия останется здесь\n' if edit else 'Переместить оригинал сюда?\n')+str(backup)):return
            verify();backup.parent.mkdir(exist_ok=True)
            if backup.parent.resolve()!=backup.parent:raise ValueError('Неверная папка для копии.')
            if edit:
                with backup.open('xb') as out:out.write(raw)
                with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as out:out.write(data);tmp=Path(out.name)
                try:
                    verify()
                    if p.read_bytes()!=raw:raise ValueError('Содержимое изменилось.')
                    os.replace(tmp,p)
                finally:tmp.unlink(missing_ok=True)
                st=p.stat();body=decode(data)[0][:1000000]
                with self.c:
                    self.c.execute("update files set body=?,preview=?,size=?,stamp=?,dt=?,topic=? where id=?",(zlib.compress(body.encode()),page_image(body),st.st_size,st.st_mtime_ns,datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),classify(str(p)+body,'Документы'),f['id']));index(self.c,f['id'],body)
            else:
                p.rename(backup)
                with self.c:
                    self.c.execute('delete from idx where rowid=?',(f['id'],));self.c.execute('delete from files where id=?',(f['id'],))
            history.log(self.c,'Правка оригинала' if edit else 'Перенос в резервную папку',f['path'],f['dt']+'   ·   '+size(f['size']),backup,d)
            self.reload()
            if edit and self.worker is None:self.start([])
            self.status.setText('Исходный файл   ·   '+str(backup))
        except Exception as ex:self.warn(ex)
if __name__=='__main__':
    app=QApplication(sys.argv);app.setStyle('Fusion');pal=QPalette()
    for role,c in [(QPalette.Window,'#191a25'),(QPalette.WindowText,'#eceef8'),(QPalette.Base,'#191a25'),(QPalette.Button,'#242635'),(QPalette.ButtonText,'#eceef8'),(QPalette.Text,'#eceef8'),(QPalette.PlaceholderText,'#9296b3'),(QPalette.Highlight,'#51427d'),(QPalette.HighlightedText,'#ffffff')]:pal.setColor(role,QColor(c))
    app.setPalette(pal);app.setStyleSheet(STYLE.replace('ARROW',Path(__file__).with_name('arrow.svg').as_posix()).replace('CHECK',Path(__file__).with_name('check.svg').as_posix()))
    app.setWindowIcon(QIcon(str(Path(__file__).with_name('polka.ico'))))
    if '--self-test' in sys.argv:
        import smoke,traceback
        try:smoke.run();print_result='OK'
        except Exception:print_result=traceback.format_exc()
        Path('check.log').write_text(print_result,encoding='utf8')
        sys.exit(0)
    if not background.single(app):sys.exit(0)
    w=Window(resident=True)
    if '--tray' in sys.argv and w.tray.active:w.tray.schedule()
    else:w.show()
    updates.resume(w)
    sys.exit(app.exec())







