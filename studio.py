from pathlib import Path
import tempfile,io,os,zlib,datetime,functools,uuid
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from PySide6.QtSvg import QSvgRenderer
from theme import button,icon,paths
import versions,drops
import core,language,history,documents as docs
paths.update(home='M3 11l9-8 9 8v10h-6v-8H9v8H3z',time='M3 12a9 9 0 1 1 9 9 9 9 0 0 1-9-9M12 6v6l4 2',translate='M2 5h12M8 2v3M5 8l7 8M12 5Q11 12 3 17M13 21l4-11 5 11M15 17h5',clean='M4 20h16M8 17l-5-5L14 2l6 6-9 9zM8 8l6 6')
def label(s,role=''):
    w=QLabel(s);w.setObjectName(role);w.setTextFormat(Qt.PlainText);return w
def box(parent,margin=22):
    v=QVBoxLayout(parent);v.setContentsMargins(margin,margin,margin,margin);v.setSpacing(14);return v
def line(v,*widgets):
    r=QHBoxLayout();r.setSpacing(10);v.addLayout(r)
    for w in widgets:
        if w is None:r.addStretch()
        else:r.addWidget(w)
    return r
def choose(parent,ext,stem):
    s,_=QFileDialog.getSaveFileName(parent,'Сохранить новую копию',str(Path.home()/'Documents'/(stem+'.'+ext)),ext.upper()+' (*.'+ext+')')
    if not s:return None
    if not s.lower().endswith('.'+ext):s+='.'+ext
    if Path(s).exists():QMessageBox.warning(parent,'Файл существует','Выберите свободное имя, чтобы сохранить оригинал.');return None
    return Path(s)
def error(parent,e):
    if isinstance(e,InterruptedError):return
    QMessageBox.warning(parent,'Полка',('Имя уже занято. Выберите другое.' if isinstance(e,FileExistsError) else str(e))[:700])
class Job(QThread):
    progress=Signal(str)
    def __init__(self,fn):
        super().__init__();self.fn=fn;self.problem=None;self.value=None
    def run(self):
        core.ctypes.windll.ole32.CoInitializeEx(None,0)
        try:self.value=self.fn(self.isInterruptionRequested,self.progress.emit)
        except Exception as e:self.problem=e
        finally:core.ctypes.windll.ole32.CoUninitialize()
class Workspace(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.job=None;self.layoutbox=box(self,25)
        self.controls=QWidget();self.v=box(self.controls,0);self.layoutbox.addWidget(self.controls,1)
        self.info=label('','hint');self.info.setWordWrap(True);self.info.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);self.abort=button('Остановить',lambda:self.job.requestInterruption());self.abort.hide()
        line(self.layoutbox,self.info,self.abort)
    def work(self,fn,after):
        if self.job:return
        self.job=Job(fn);self.after=after;self.controls.setEnabled(False);self.abort.show();self.info.setText('Подготовка…')
        self.job.progress.connect(self.info.setText);self.job.finished.connect(self.finished);self.job.start()
    def finished(self):
        task=self.job;self.job=None;self.abort.hide();self.controls.setEnabled(True);task.deleteLater()
        try:
            if task.problem:raise task.problem
            if task.isInterruptionRequested():raise InterruptedError
            self.after(task.value)
        except Exception as ex:
            self.info.setText('Остановлено' if isinstance(ex,InterruptedError) else 'Не удалось завершить операцию');error(self,ex)
class TextPage(Workspace):
    def __init__(self,w):
        super().__init__(w);self.source='';self.meta='';v=self.v
        self.title='Переводчик';self.setAcceptDrops(True);versions.new(self);self.loading=False
        self.badge=label('Новый текст','hint')
        line(v,label(self.title,'heading'),self.badge,None,button('Из каталога',self.catalog),button('Открыть файл…',self.open_file))
        self.start=button('Перевести',self.run,True)
        self.method=QComboBox();self.method.addItems(['Нейронный перевод','Обычный · по словарю'])
        self.method.currentIndexChanged.connect(self.hint)
        line(v,self.method,label('Английский    →    Русский','title'),None,self.start)
        self.split=QSplitter();self.split.setHandleWidth(16);v.addWidget(self.split,1)
        self.left=QPlainTextEdit();self.right=QPlainTextEdit()
        self.left.setPlaceholderText('Перетащите сюда один или несколько файлов или вставьте текст…')
        self.right.setPlaceholderText('Здесь появится перевод. Его можно редактировать.')
        self.debounce=QTimer(self);self.debounce.setSingleShot(True);self.debounce.timeout.connect(self.flush)
        for edit in (self.left,self.right):
            edit.setAcceptDrops(False);edit.viewport().setAcceptDrops(False)
            edit.textChanged.connect(self.changed)
        self.counts=[]
        for i,editor in enumerate((self.left,self.right)):
            pane=QWidget();col=box(pane,0);self.split.addWidget(pane);count=label('0 знаков','hint');self.counts.append(count)
            line(col,label(('English','Русский')[i],'title'),None,count)
            col.addWidget(editor,1);editor.textChanged.connect(lambda e=editor,c=count:c.setText(f'{len(e.toPlainText()):,} зн.'))
        self.format=QComboBox();self.format.addItems(['TXT','DOCX','PDF'])
        line(v,button('Вставить',self.paste),button('Сбросить',self.reset),None,button('Копировать',self.copy),self.format,button('Сохранить…',self.save))
        self.hint()
        sc=QShortcut(QKeySequence('Ctrl+Return'),self);sc.setContext(Qt.WidgetWithChildrenShortcut);sc.activated.connect(self.run)
    def changed(self):
        if not self.loading:
            self.pending=True
            if self.left.document().isRedoAvailable() or self.right.document().isRedoAvailable():self.flush()
            else:self.debounce.start(900)
    def flush(self):
        if not self.debounce.isActive() and not getattr(self,'pending',False):return
        versions.text_save(self);self.pending=False
    def hint(self):
        self.info.setText('Перетащите документы из Проводника.    Ctrl + Enter — перевести.' if not self.method.currentIndex() else 'Пословный перевод без согласования. Неизвестные слова останутся в оригинале.')
    def dragEnterEvent(self,e):
        if drops.local(e) and not self.job:e.setDropAction(Qt.CopyAction);e.accept()
    def dropEvent(self,e):drops.receive(self,e)
    def reset(self):
        self.flush();self.loading=True;self.left.clear();self.right.clear();self.loading=False;self.source='';self.meta='';versions.new(self);self.badge.setText('Новый текст');self.hint()
    def paste(self):
        self.left.insertPlainText(QApplication.clipboard().text())
    def place(self,s,src='',meta=''):
        self.reset();self.loading=True;self.source=str(src);self.meta=meta;self.left.setPlainText(s);self.loading=False
        self.info.setText(Path(src).name if src else 'Текст загружен')
        versions.text_save(self,'Исходный текст')
    def catalog(self):
        f=self.w.f
        if not f or not f['body']:return self.info.setText('Выберите файл с текстом во вкладке «Поиск».')
        self.place(zlib.decompress(f['body']).decode(),f['path'],f['dt']+' · '+self.w.drives[f['d']])
        self.drive=f['d']
        with self.w.c:self.w.c.execute('update versions set drive=? where id=?',(self.drive,self.head))
    def open_file(self):
        names,_=QFileDialog.getOpenFileNames(self,'Открыть документы','','Документы (*.txt *.doc *.docx *.md *.odt *.rtf *.pdf *.csv *.png *.jpg *.jpeg *.bmp *.tiff *.webp)')
        if names:self.load(names)
    def load(self,names):
        self.flush()
        def read(stop,progress):
            parts=[];details=[]
            for name in names:
                if stop():raise InterruptedError
                p=Path(name);e=p.suffix[1:].lower();progress('Читаю   ·   '+p.name)
                if e not in core.PLAIN|core.OFFICE|core.IMAGES|{'pdf','doc'}:raise ValueError('Не поддерживается файл '+p.name)
                if p.stat().st_size>150000000:raise ValueError('Файл больше 150 МБ.')
                meta=history.metadata(p)
                if e=='doc':
                    with tempfile.TemporaryDirectory() as t:data='\n'.join(docs.render(r,2200,True) for r in docs.prepare(p,t) if not stop())
                else:
                    data,_,status=core.extract(p,e,stop)
                    if not data:raise ValueError(p.name+' · '+status)
                    if status.startswith('Перв'):meta+='\n'+status
                parts.append(data);details.append(meta)
            if stop():raise InterruptedError
            return '\n\n'.join(parts),str(names[0]) if len(names)==1 else f'Документы ({len(names)})','\n\n'.join(details)
        self.work(read,lambda args:self.place(*args))
    def run(self):
        self.flush();s=self.left.toPlainText()
        if not s.strip():return self.info.setText('Сначала добавьте исходный текст.')
        neural=self.method.currentIndex()==0
        self.work(lambda stop,progress:language.translate(s,neural,stop,progress),self.result)
    def result(self,text):
        self.right.setPlainText(text)
        action='Перевод · '+self.method.currentText()
        stats=f'{len(self.left.toPlainText()):,} → {len(text):,} знаков'
        self.info.setText('Готово   ·   '+stats)
        versions.text_save(self,action);self.pending=False
        history.log(self.w.c,action,self.source or 'Введённый текст',stats+'\n'+self.meta)
    def copy(self):
        if self.right.toPlainText():QApplication.clipboard().setText(self.right.toPlainText());self.info.setText('Скопировано')
    def save(self):
        self.flush();text=self.right.toPlainText()
        if not text.strip():return self.info.setText('Поле результата пустое.')
        ext=self.format.currentText().lower();dest=choose(self,ext,'Перевод')
        if not dest:return
        try:
            if ext=='pdf':
                b=QByteArray();buf=QBuffer(b);buf.open(QIODevice.WriteOnly);writer=QPdfWriter(buf);writer.setResolution(96);writer.setPageSize(QPageSize(QPageSize.A4))
                doc=QTextDocument();doc.setDefaultFont(QFont('Segoe UI',11));doc.setPlainText(text);doc.print_(writer);del writer;buf.close()
                data=docs.strip_pdf(bytes(b))
            else:data=docs.words_file([text]) if ext=='docx' else text.encode('utf8')
            docs.write_new(dest,data);self.info.setText('Сохранено   ·   '+str(dest));history.log(self.w.c,self.title+' · экспорт '+ext.upper(),self.source,self.meta,dest)
        except Exception as ex:error(self,ex)


def pixmap(im):
    rgb=im.convert('RGB');raw=rgb.tobytes()
    return QPixmap.fromImage(QImage(raw,rgb.width,rgb.height,rgb.width*3,QImage.Format_RGB888).copy())
class PdfPage(Workspace):
    def __init__(self,w):
        super().__init__(w);self.tmp=tempfile.TemporaryDirectory(prefix='polka-pages-')
        self.refs=[];self.sources={};self.undo=[];self.redo=[];self.icons={};self.dirty=False;self.setAcceptDrops(True)
        v=self.v
        versions.new(self);self.keys={};self.badge=label('Новая сборка','hint')
        self.add=button('Добавить файлы…',self.pick,True)
        line(v,label('PDF-мастерская','heading'),self.badge,None,button('Из каталога',self.catalog),self.add)
        self.position=QComboBox();self.position.addItems(['Добавлять в конец','Вставлять после выбранной'])
        self.pages=drops.Pages(self);self.pages.setToolTip('Перетащите миниатюры, чтобы изменить порядок страниц');self.pages.setSelectionMode(QAbstractItemView.ExtendedSelection);self.pages.setIconSize(QSize(72,90));self.pages.setSpacing(2)
        self.pages.itemSelectionChanged.connect(self.preview)
        line(v,self.position,None,button('Выше',lambda:self.move(-1)),button('Ниже',lambda:self.move(1)),button('Повернуть 90°',self.rotate),button('Убрать',self.remove),button('Отменить',lambda:self.revert(False)),button('Повторить',lambda:self.revert(True)),button('Сбросить',self.clear))
        split=QSplitter();split.setHandleWidth(18);v.addWidget(split,1)
        split.addWidget(self.pages);self.pages.setMinimumWidth(212)
        self.view=QScrollArea();self.view.setAcceptDrops(False);self.view.viewport().setAcceptDrops(False);self.pic=label('');self.pic.setAlignment(Qt.AlignCenter);self.view.setWidget(self.pic);self.view.setAlignment(Qt.AlignCenter);self.view.setWidgetResizable(True)
        split.addWidget(self.view);split.setSizes([320,940]);split.setChildrenCollapsible(False)
        self.zoom=QComboBox();self.zoom.addItems(['Вся страница','По ширине','100 %','150 %']);self.zoom.currentIndexChanged.connect(self.preview)
        self.fmt=QComboBox();self.fmt.addItems(['PDF','DOCX','PNG','JPEG','TXT']);self.fmt.currentIndexChanged.connect(self.hint)
        self.selection=QComboBox();self.selection.addItems(['Все страницы','Выбранные'])
        self.res=QComboBox();self.res.addItems(['1600 px','2400 px','3500 px']);self.res.setCurrentIndex(1)
        self.caption=label('','hint')
        line(v,self.caption,self.zoom,None,self.selection,self.fmt,self.res,button('Экспорт…',self.export,True))
        self.thumb=QTimer(self);self.thumb.setInterval(30);self.thumb.timeout.connect(self.thumbnail)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.preview)
        self.hint();self.refresh()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'timer'):self.timer.start(140)
    def hint(self):
        fmt=self.fmt.currentText();self.res.setVisible(fmt in ('PNG','JPEG'))
        self.info.setText({'PDF':'Объедините файлы или сохраните выбранные страницы отдельно. Исходники остаются на месте.','DOCX':'Редактируемый Word из текста страниц. Для сканов используется OCR. Исходная вёрстка не сохраняется.','TXT':'Текст выбранных страниц в UTF-8. Для сканов используется OCR.'}.get(fmt,'Каждая страница будет отдельной картинкой. Размер задан по длинной стороне.'))
    def dragEnterEvent(self,e):
        if drops.local(e) and not self.job:e.setDropAction(Qt.CopyAction);e.accept()
    def dropEvent(self,e):drops.receive(self,e)
    def reorder(self,slot):
        sel=self.selected()
        if not sel:return
        pos=slot-sum(i<slot for i in sel)
        ordered=[r for i,r in enumerate(self.refs) if i not in sel]
        ordered[pos:pos]=[self.refs[i] for i in sel]
        if self.refs==ordered:return
        self.remember();self.refs=ordered;self.refresh(list(range(pos,pos+len(sel))));self.record('Перетаскивание страниц',self.refs)
    def pick(self):
        names,_=QFileDialog.getOpenFileNames(self,'Добавить в документ','','PDF, Word и изображения (*.pdf *.doc *.docx *.odt *.rtf *.txt *.md *.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp)')
        if names:self.load(names)
    def catalog(self):
        f=self.w.f
        if not f or f['d'] not in self.w.live:return self.info.setText('Выберите оригинал на подключённом диске во вкладке «Поиск».')
        self.load([self.w.path])
    def load(self,names,at=None):
        pos=len(self.refs)
        if self.position.currentIndex() and self.selected():pos=max(self.selected())+1
        if at is not None:pos=at
        def read(stop,progress):
            added=[];meta={};keys={}
            for name in names:
                if stop():raise InterruptedError
                p=Path(name)
                if p.suffix.lower() not in {'.pdf','.doc','.docx','.odt','.rtf','.txt','.md'}|{'.'+k for k in core.IMAGES}:raise ValueError('Неподдерживаемый тип файла.')
                progress('Подготовка   ·   '+p.name)
                rows=docs.prepare(p,self.tmp.name)
                keys[rows[0][0]]=versions.stash(rows[0][0]);meta[rows[0][0]]=(p,history.metadata(p));added.extend(rows)
            if stop():raise InterruptedError
            return added,meta,keys
        def finish(result):
            added,meta,keys=result;self.sources.update(meta);self.keys.update(keys)
            if not self.refs and self.head:versions.new(self);self.undo.clear();self.redo.clear()
            self.remember();self.refs[pos:pos]=added;self.refresh([pos]);self.record('Добавление страниц',added)
            self.info.setText(f'Добавлено страниц   ·   {len(added)}')
        self.work(read,finish)
    def record(self,action,refs,dest=''):
        if not dest and action not in ("Повтор действия","Отмена действия"):versions.pdf_save(self,action)
        items=list(dict.fromkeys(r[0] for r in refs));names=[str(self.sources[key][0]) for key in items]
        order=', '.join(f'{items.index(k)+1}.{n+1}'+(f' ({a}°)' if a else '') for k,n,a in refs)
        details='Страницы по источникам    '+order+'\n\n'+'\n\n'.join(self.sources[k][1] for k in items)
        history.log(self.w.c,action,' • '.join(names),details,dest)
    def remember(self):
        self.undo.append((self.refs.copy(),self.selected(),self.project,self.head,self.vtitle));self.undo=self.undo[-40:];self.redo.clear();self.dirty=True
    def revert(self,forward):
        src,tgt=(self.redo,self.undo) if forward else (self.undo,self.redo)
        if not src:return
        tgt.append((self.refs.copy(),self.selected(),self.project,self.head,self.vtitle));self.refs,sel,self.project,self.head,self.vtitle=src.pop();self.refresh(sel);self.dirty=True
        r=versions.fetch(self.w.c,self.head);self.badge.setText(f"Ветка {r['branch']}   ·   № {r['id']}" if r else 'Новая сборка')
        self.record('Повтор действия' if forward else 'Отмена действия',self.refs)
    def selected(self):return sorted(self.pages.row(i) for i in self.pages.selectedItems())
    def move(self,delta):
        sel=self.selected()
        if not sel or min(sel)+delta<0 or max(sel)+delta>=len(self.refs):return
        self.remember()
        for i in (sel if delta<0 else reversed(sel)):self.refs[i],self.refs[i+delta]=self.refs[i+delta],self.refs[i]
        self.refresh([i+delta for i in sel]);self.record('Порядок страниц',self.refs)
    def rotate(self):
        sel=self.selected()
        if not sel:return
        self.remember()
        for i in sel:
            p,n,r=self.refs[i];self.refs[i]=(p,n,(r+90)%360)
        self.refresh(sel);self.record('Поворот страниц',[self.refs[i] for i in sel])
    def remove(self):
        sel=self.selected()
        if not sel:return
        self.remember();removed=[self.refs[i] for i in sel]
        for i in reversed(sel):self.refs.pop(i)
        self.refresh([min(sel[0],len(self.refs)-1)]);self.record('Страницы убраны из сборки',removed)
    def clear(self):
        if self.refs:
            self.remember();previous=self.refs;self.refs=[];self.refresh();self.record('Сборка очищена',previous)
    def refresh(self,sel=None):
        self.pages.blockSignals(True);self.pages.clear()
        for i,ref in enumerate(self.refs):
            p,n,a=ref;name=self.sources[p][0].name
            item=QListWidgetItem(self.icons.get(ref,icon('doc')),f'   {i+1:02d}    ·    стр. {n+1}\n   '+self.fontMetrics().elidedText(name,Qt.ElideMiddle,156))
            item.setSizeHint(QSize(210,108));item.setToolTip(name+f'    ·    {a}°');self.pages.addItem(item)
        if self.refs:
            sel=[i for i in (sel or [0]) if 0<=i<len(self.refs)] or [0]
            self.pages.clearSelection();self.pages.setCurrentRow(sel[0],QItemSelectionModel.ClearAndSelect)
            for i in sel:self.pages.item(i).setSelected(True)
            self.pages.scrollToItem(self.pages.item(sel[0]))
        self.pages.blockSignals(False);self.preview();self.cursor=0;self.thumb.start()
    def thumbnail(self):
        if not self.isVisible():self.thumb.stop();return
        while self.cursor<len(self.refs):
            i=self.cursor;self.cursor+=1;ref=self.refs[i]
            if ref in self.icons:continue
            try:
                self.icons[ref]=QIcon(pixmap(docs.render(ref,125)));self.pages.item(i).setIcon(self.icons[ref])
            except Exception:pass
            return
        self.thumb.stop()
    def preview(self,*_):
        ids=self.selected();self.caption.setText(f'Страниц {len(self.refs)}   ·   Выбрано {len(ids)}');self.pic.clear()
        if not ids:
            self.pic.setMinimumSize(0,0);self.pic.setText('Перетащите сюда PDF, Word или изображения\n\nМожно добавить несколько файлов сразу');return
        i=self.pages.currentRow();i=i if i in ids else ids[0]
        try:
            pix=pixmap(docs.render(self.refs[i],1600));size=self.view.viewport().size();zoom=self.zoom.currentIndex()
            if zoom==0:pix=pix.scaled(max(120,size.width()-30),max(120,size.height()-30),Qt.KeepAspectRatio,Qt.SmoothTransformation)
            elif zoom==1:pix=pix.scaledToWidth(max(120,size.width()-36),Qt.SmoothTransformation)
            else:pix=pix.scaledToWidth(850 if zoom==2 else 1275,Qt.SmoothTransformation)
            self.pic.setMinimumSize(pix.size());self.pic.setPixmap(pix)
        except Exception as e:self.pic.setText('Не удалось показать страницу. '+str(e)[:160])
    def export(self):
        refs=[self.refs[i] for i in self.selected()] if self.selection.currentIndex() else self.refs.copy()
        if not refs:return self.info.setText('Добавьте и выберите страницы для экспорта.')
        fmt=self.fmt.currentText();ext='jpg' if fmt=='JPEG' else fmt.lower()
        dest=choose(self,ext,'Документ — копия')
        if not dest:return
        edge=int(self.res.currentText().split()[0])
        multiple=fmt in ('PNG','JPEG') and len(refs)>1
        if multiple and any(dest.with_name(f'{dest.stem}-{i+1:03d}'+dest.suffix).exists() for i in range(len(refs))):
            return self.info.setText('Один из файлов уже существует. Выберите другое имя.')
        def done(_):
            result=str(dest) if not multiple else str(dest.parent/(dest.stem+'-001'+dest.suffix))+f' и ещё {len(refs)-1}'
            self.record('Экспорт '+fmt,refs,result);self.info.setText('Готово   ·   '+result)
            if fmt=='PDF' and refs==self.refs:self.dirty=False
        self.work(lambda stop,report:docs.convert(refs,fmt,dest,stop,report,edge),done)


class Log(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;v=box(self,28)
        line(v,label('История изменений','heading'),None,button('Обновить',self.reload))
        self.search=QLineEdit();self.search.setPlaceholderText('Поиск по названию файла, действию или пути');self.search.setClearButtonEnabled(True);self.search.textChanged.connect(self.reload);v.addWidget(self.search)
        sp=QSplitter();sp.setHandleWidth(18);v.addWidget(sp,1)
        self.table=QTableWidget(0,3);t=self.table;t.setHorizontalHeaderLabels(['Когда','Действие','Источник']);t.verticalHeader().hide();t.setShowGrid(False);t.setAlternatingRowColors(True);t.setWordWrap(False)
        t.verticalHeader().setDefaultSectionSize(48);t.setColumnWidth(0,176);t.setColumnWidth(1,230);t.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers);t.setSelectionBehavior(QAbstractItemView.SelectRows);t.setSelectionMode(QAbstractItemView.SingleSelection);t.currentCellChanged.connect(self.show_record);sp.addWidget(t)
        self.info=QPlainTextEdit();self.info.setReadOnly(True);sp.addWidget(self.info);sp.setSizes([775,450])
        v.addWidget(label('Последние 500 совпадений. Журнал хранится в кэше этого компьютера. Снимки доступны в разделе «Ветки».','hint'))
    def reload(self,*_):
        s='%'+self.search.text()+'%'
        self.rows=self.w.c.execute("""select j.*,d.name as volume from journal j left join drives d on j.drive=d.id
            where source like ? or output like ? or action like ? order by seq desc limit 500""",(s,s,s)).fetchall()
        t=self.table;t.blockSignals(True);t.setRowCount(0);t.setRowCount(len(self.rows))
        for i,r in enumerate(self.rows):
            for j,text in enumerate((r['ts'],r['action'],Path(r['source'] or r['output']).name or 'Текст')):
                it=QTableWidgetItem(text);it.setToolTip(text);t.setItem(i,j,it)
        t.blockSignals(False)
        if self.rows:t.setCurrentCell(0,0)
        else:self.info.setPlainText('Пока нет записей. Здесь будут видны изменения файлов после обновления индекса, правки страниц и экспорт.')
    def show_record(self,i,*_):
        if i<0:return
        r=self.rows[i]
        self.info.setPlainText('\n\n'.join(v for v in (r['action']+'   ·   '+r['ts'],r['volume'],r['source'],r['detail'],'Сохранено\n'+r['output'] if r['output'] else '') if v))
class Journal(QTabWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.versions=versions.Tree(w);self.log=Log(w);self.addTab(self.versions,'Ветки и версии');self.addTab(self.log,'Журнал действий')
    def reload(self):self.versions.reload();self.log.reload()
def artwork(k,color):
    art=[
    '<g transform="rotate(-9 115 85)"><rect x="57" y="46" width="103" height="72" rx="10" fill="url(#g)"/><rect x="70" y="58" width="58" height="5" rx="2" fill="#ffffff" opacity=".8"/><rect x="70" y="70" width="76" height="5" rx="2" fill="#ffffff" opacity=".55"/></g><circle cx="142" cy="93" r="30" fill="#33265c" opacity=".77"/><circle cx="142" cy="93" r="30" fill="none" stroke="#e4dcff" stroke-width="8"/><path d="M164 115l24 21" stroke="#e4dcff" stroke-width="11" stroke-linecap="round"/>',
    '<g transform="rotate(-10 98 72)"><path d="M59 37h67q10 0 10 10v43q0 10-10 10H85l-20 15v-15q-16 0-16-12V47q0-10 10-10" fill="url(#g)"/><path d="M73 84l14-32 14 32M78 74h18" stroke="#164844" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" fill="none"/></g><g transform="rotate(8 155 94)"><path d="M118 64h59q10 0 10 10v39q0 10-10 10h-2v12l-18-12h-39q-10 0-10-10V74q0-10 10-10" fill="#e1fff7"/><path d="M158 109V78h-14a9 9 0 1 0 0 18h14m-12 0-12 13" fill="none" stroke="#28776a" stroke-width="5" stroke-linecap="round"/></g>',
    '<g transform="rotate(-12 105 85)"><rect x="70" y="32" width="82" height="101" rx="10" fill="url(#g)"/></g><g transform="rotate(9 130 82)"><path d="M101 26h46l24 24v72q0 8-8 8h-62q-8 0-8-8V34q0-8 8-8" fill="#fff3e9"/><path d="M147 26v24h24" fill="#ffb28f"/><path d="M107 67h49m-49 14h34" stroke="#ed916c" stroke-width="5" stroke-linecap="round"/></g><rect x="67" y="95" width="69" height="30" rx="7" fill="#ec795d"/><path d="M79 118v-16h6a5 5 0 0 1 0 10h-6m17-10v16h4q9 0 9-8t-9-8zm20 16v-16h10m-10 8h8" stroke="#fff" stroke-width="3" fill="none"/>',
    '<rect x="58" y="41" width="112" height="84" rx="13" fill="url(#g)"/><path d="M78 62h48m-48 18h56m-56 18h38" stroke="#25486d" stroke-linecap="round" stroke-width="6"/><path d="M164 21q0 36 34 36-34 0-34 36 0-36-34-36 34 0 34-36" fill="#effaff"/><path d="M145 86q0 18 18 18-18 0-18 18 0-18-18-18 18 0 18-18" fill="#fff"/>'][k]
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 160"><defs><linearGradient id="g" x1="0" x2="0.9" y1="0" y2="1"><stop stop-color="{color}"/><stop offset="1" stop-color="{QColor(color).darker(157).name()}"/></linearGradient></defs><ellipse cx="120" cy="85" rx="108" ry="47" transform="rotate(-19 120 85)" fill="none" stroke="{color}" stroke-opacity=".27" stroke-dasharray="3 5"/><circle cx="30" cy="80" r="3" fill="{color}"/><circle cx="193" cy="34" r="2" fill="{color}"/>{art}</svg>'
    pix=QPixmap(480,320);pix.fill(Qt.transparent);p=QPainter(pix);QSvgRenderer(svg.encode()).render(p);p.end();pix.setDevicePixelRatio(2);return pix
class Home(QWidget):
    def __init__(self,w):
        super().__init__();v=box(self,38);v.addStretch()
        title=label('Что хотите сделать?');title.setStyleSheet("font:700 29pt 'Segoe UI';letter-spacing:-1px");title.setAlignment(Qt.AlignCenter);v.addWidget(title)
        line2=label('Выберите рабочую область. При переключении открытые документы останутся на месте.','hint');line2.setAlignment(Qt.AlignCenter);v.addWidget(line2);v.addSpacing(15)
        row=QHBoxLayout();row.setSpacing(18);v.addLayout(row)
        for i,(name,desc,col) in enumerate([('Поиск','Найти документ на диске или в облаке по описанию.','#b4a0ff'),('Переводчик','Перевести с английского на русский без интернета.','#80e4c2'),('PDF-мастерская','Собрать страницы, сохранить Word или изображения.','#ffab86')]):
            card=QPushButton();card.setCursor(Qt.PointingHandCursor);card.setMinimumHeight(366);card.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            card.setStyleSheet(f"QPushButton{{min-height:366px;border-radius:20px;background:#1c1e2b;border:1px solid #34374a;padding:0}}QPushButton:hover{{background:#252738;border-color:{col}}}QPushButton:pressed{{background:#303449}}")
            card.clicked.connect(lambda _,k=i+1:w.switch(k));lay=box(card,20);lay.setSpacing(10)
            picture=label('');picture.setPixmap(artwork(i,col).scaled(410,274,Qt.KeepAspectRatio,Qt.SmoothTransformation));picture.setAlignment(Qt.AlignCenter);lay.addWidget(picture)
            head=label(name,'title');lay.addWidget(head)
            body=label(desc,'hint');body.setWordWrap(True);lay.addWidget(body);lay.addStretch()
            cta=label('Открыть     →');cta.setStyleSheet("color:"+col+";font:600 10pt 'Segoe UI'");lay.addWidget(cta)
            for x in (picture,head,body,cta):x.setAttribute(Qt.WA_TransparentForMouseEvents)
            row.addWidget(card,1)
        w.update_btn=button('Обновления',lambda:w.updater.manual_check());w.update_btn.setIcon(icon('refresh'))
        v.addSpacing(8);bottom=line(v,None,w.update_btn,button('История изменений',lambda:w.switch(4)),button('Фон и автозагрузка',lambda:w.tray.configure()),button('Оформление',w.customize),None);v.addStretch()
def setup(w):
    central=QWidget();layout=box(central,0);layout.setSpacing(0)
    search=w.takeCentralWidget();w.setCentralWidget(central)
    head=QFrame();head.setObjectName('rail');layout.addWidget(head);bar=QHBoxLayout(head);bar.setContentsMargins(23,12,23,12);bar.setSpacing(7)
    logo=label('');logo.setPixmap(QApplication.windowIcon().pixmap(34,34));bar.addWidget(logo);bar.addWidget(label('Полка','brand'));bar.addStretch()
    w.nav=[];w.stack=QStackedWidget();layout.addWidget(w.stack,1)
    w.trans=TextPage(w);w.pdf=PdfPage(w);w.journal=Journal(w);w.home=Home(w)
    w.areas=(w.trans,w.pdf)
    for i,(text,key,page) in enumerate(zip(['Главная','Поиск','Переводчик','PDF','История'],['home','search','translate','doc','time'],[w.home,search,w.trans,w.pdf,w.journal])):
        w.stack.addWidget(page);b=button('  '+text,lambda _,k=i:w.switch(k));b.setIcon(icon(key));b.setCheckable(True)
        b.setStyleSheet('QPushButton{padding:8px 13px;border:0;background:transparent;color:#bec2d9}QPushButton:checked{background:#373352;color:#f5f2ff}QPushButton:hover{background:#2b2d40}')
        bar.addWidget(b);w.nav.append(b)
        shortcut=QShortcut(QKeySequence('Alt+'+str(i+1)),w);shortcut.activated.connect(lambda k=i:w.switch(k))
    bar.addStretch();pref=button('',w.customize);pref.setIcon(icon('sliders'));pref.setToolTip('Оформление');bar.addWidget(pref)
    helpbtn=button('Справка',w.help);helpbtn.setIcon(icon('help'));helpbtn.setToolTip('Справка по открытой странице   ·   F1');bar.addWidget(helpbtn)
    QShortcut(QKeySequence('F1'),w,activated=w.help)
    w.switch(0)
def switch(w,i):
    w.stack.setCurrentIndex(i)
    for j,b in enumerate(w.nav):b.setChecked(i==j)
    if i!=2:w.trans.flush()
    if i==4:w.journal.reload()
    if i==1:w.search.setFocus()
    if i==3:w.pdf.timer.start(80);w.pdf.thumb.start()



