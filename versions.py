from pathlib import Path
import zlib,json,uuid,hashlib,shutil,difflib,re
import core
from PySide6.QtCore import *
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from theme import button,icon
SCHEMA="""
CREATE TABLE IF NOT EXISTS versions (
 id INTEGER PRIMARY KEY, ts TEXT DEFAULT(datetime('now','localtime')), project TEXT NOT NULL,
 parent INTEGER, branch INTEGER NOT NULL DEFAULT 1, kind TEXT, title TEXT, action TEXT, payload BLOB,
 detail TEXT, drive TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS parents ON versions(parent);
CREATE INDEX IF NOT EXISTS projects ON versions(project,id);
CREATE INDEX IF NOT EXISTS branch_tip ON versions(project,branch,id);
CREATE TRIGGER IF NOT EXISTS scanned_v4 AFTER UPDATE OF body,note,stamp ON files
WHEN OLD.stamp IS NOT NEW.stamp OR OLD.size IS NOT NEW.size OR OLD.body IS NOT NEW.body OR OLD.note IS NOT NEW.note
BEGIN
 INSERT INTO versions(project,kind,title,action,payload,detail,drive)
 SELECT 'file:'||OLD.d||'|'||OLD.path,'file',OLD.path,'До изменения',OLD.body,
 OLD.dt||' · '||OLD.size||' Б'||char(10)||OLD.note,OLD.d
 WHERE NOT EXISTS(SELECT 1 FROM versions WHERE project='file:'||OLD.d||'|'||OLD.path);
 INSERT INTO versions(project,parent,kind,title,action,payload,detail,drive)
 VALUES('file:'||NEW.d||'|'||NEW.path,
 (SELECT max(id) FROM versions WHERE project='file:'||NEW.d||'|'||NEW.path AND branch=1),
 'file',NEW.path,CASE WHEN OLD.note IS NOT NEW.note THEN 'Описание' ELSE 'Новая версия' END,
 NEW.body,NEW.dt||' · '||NEW.size||' Б'||char(10)||NEW.note,NEW.d);
END;
CREATE TRIGGER IF NOT EXISTS archived_v4 BEFORE DELETE ON files BEGIN
 INSERT INTO versions(project,parent,kind,title,action,payload,detail,drive)
 VALUES('file:'||OLD.d||'|'||OLD.path,
 (SELECT max(id) FROM versions WHERE project='file:'||OLD.d||'|'||OLD.path AND branch=1),
 'file',OLD.path,'Перед удалением из каталога',OLD.body,OLD.dt||' · '||OLD.size||' Б'||char(10)||OLD.note,OLD.d);
END;
"""
def fetch(c,i):
    return c.execute('select * from versions where id=?',(i,)).fetchone()
def unpack(row):
    if not row['payload']:return {}
    txt=zlib.decompress(row['payload']).decode()
    return {'left':txt,'right':'','source':row['title'],'meta':row['detail'],'mode':0} if row['kind']=='file' else json.loads(txt)
def new(page):
    page.project=uuid.uuid4().hex;page.head=None;page.drive='';page.vtitle=''
def commit(page,kind,title,action,state):
    c=page.w.c;data=zlib.compress(json.dumps(state,ensure_ascii=False,separators=(',',':')).encode(),5)
    with c:
        par=fetch(c,page.head)
        if par and par['payload']==data and par['kind']==kind:return
        branch=par['branch'] if par else 1
        if (par and (par['kind']!=kind or c.execute('select 1 from versions where parent=? limit 1',(page.head,)).fetchone())) or (not par and c.execute('select 1 from versions where project=?',(page.project,)).fetchone()):
            branch=c.execute('select max(branch)+1 from versions where project=?',(page.project,)).fetchone()[0]
        page.head=c.execute('insert into versions(project,parent,branch,kind,title,action,payload,detail,drive) values(?,?,?,?,?,?,?,?,?)',(page.project,page.head,branch,kind,title,action,data,state.get('meta',''),page.drive)).lastrowid
    page.badge.setText(f'Ветка {branch}   ·   № {page.head}')
def text_save(page,action='Правка текста'):
    page.debounce.stop()
    if page.loading or (not page.head and not page.left.toPlainText() and not page.right.toPlainText()):return
    state=dict(left=page.left.toPlainText(),right=page.right.toPlainText(),source=page.source,meta=page.meta,mode=page.method.currentIndex())
    if not page.vtitle:page.vtitle=Path(page.source).name if page.source else 'Текст '+QDateTime.currentDateTime().toString('dd.MM HH:mm:ss')
    if action=='Правка текста' and page.head and (page.left.document().isRedoAvailable() or page.right.document().isRedoAvailable()):
        previous=fetch(page.w.c,page.head)
        for _ in range(60):
            if not previous or not previous['parent']:break
            previous=fetch(page.w.c,previous['parent'])
            if previous and unpack(previous)==state:
                page.head=previous['id'];page.badge.setText(f"Ветка {previous['branch']}   ·   № {page.head}");return
    commit(page,'text',page.vtitle,action,state)
def stash(path):
    folder=core.HOME/'pages';folder.mkdir(exist_ok=True,parents=True)
    with path.open('rb') as f:key=hashlib.file_digest(f,'sha256').hexdigest()
    dest=folder/(key+'.pdf')
    if not dest.exists():
        tmp=folder/(uuid.uuid4().hex+'.part')
        try:shutil.copyfile(path,tmp);tmp.rename(dest)
        finally:tmp.unlink(missing_ok=True)
    return key
def pdf_save(page,action):
    if not page.refs and not page.head:return
    if not page.vtitle:page.vtitle=page.sources[page.refs[0][0]][0].name
    files={};refs=[]
    for p,i,r in page.refs:
        key=page.keys[p];src,meta=page.sources[p]
        files[key]=[str(src),meta];refs.append([key,i,r])
    commit(page,'pdf',page.vtitle,action,dict(files=files,refs=refs))
def restore(w,row):
    data=unpack(row);is_pdf=row['kind']=='pdf';page=w.pdf if is_pdf else w.trans
    if page.job:raise ValueError('Дождитесь завершения текущей операции.')
    if not data:raise ValueError('Сохранены только свойства файла.')
    if is_pdf:
        sources={};keys={};refs=[]
        for key,i,r in data['refs']:
            if not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Ошибка снимка.')
            p=core.HOME/'pages'/(key+'.pdf')
            if not p.is_file():raise ValueError('Не найдена копия PDF в кэше.')
            src,meta=data['files'][key];sources[p]=(Path(src),meta);keys[p]=key;refs.append((p,i,r))
        page.sources.update(sources);page.keys.update(keys);page.refs=refs;page.undo.clear();page.redo.clear();page.refresh();page.dirty=False
    else:
        page.flush();page.loading=True
        try:
            page.source=data['source'];page.meta=data['meta'];page.method.setCurrentIndex(data['mode'])
            page.left.setPlainText(data['left']);page.right.setPlainText(data['right']);page.debounce.stop()
        finally:page.loading=False
    page.project=row['project'];page.head=row['id'];page.drive=row['drive'];page.vtitle=row['title']
    page.badge.setText(f"Ветка {row['branch']}   ·   № {row['id']}")
    page.info.setText('Версия открыта. Новые правки сохранятся отдельно, если у неё уже есть продолжение.')
    w.switch(3 if is_pdf else 2)
def lines(row):
    if not row:return []
    data=unpack(row)
    if row['kind']=='pdf':
        return [f'{Path(data["files"][key][0]).name}   ·   стр. {i+1}   ·   {r}°' for key,i,r in data['refs']]
    return (data.get('left','')+'\n\n'+data.get('right','')).splitlines()
class Tree(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;v=QVBoxLayout(self);v.setSpacing(12)
        top=QHBoxLayout();v.addLayout(top);self.search=QLineEdit();self.search.setPlaceholderText('Название документа или действие');self.search.setClearButtonEnabled(True)
        self.projects=QComboBox();self.projects.setMinimumWidth(310);self.projects.setMaximumWidth(450)
        top.addWidget(self.projects);top.addWidget(self.search);top.addWidget(button('Обновить',self.reload))
        sp=QSplitter();sp.setHandleWidth(18);v.addWidget(sp,1)
        self.tree=QTreeWidget();self.tree.setHeaderLabels(['Версии и ветки','Сохранено']);self.tree.setColumnWidth(0,395);self.tree.setIndentation(19);self.tree.setUniformRowHeights(True)
        self.tree.setStyleSheet('QTreeWidget{background:#1b1d29;border:1px solid #36384a;border-radius:10px}QTreeWidget::item{height:39px;padding:2px}QTreeWidget::item:selected{background:#40385e;color:white}')
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection);sp.addWidget(self.tree)
        self.preview=QPlainTextEdit();self.preview.setReadOnly(True);sp.addWidget(self.preview);sp.setSizes([654,586])
        bottom=QHBoxLayout();v.addLayout(bottom)
        self.compare=button('Сравнить',self.diff);self.open=button('Продолжить с версии',self.checkout,True)
        explain=QLabel('Выберите одну версию для сравнения с предыдущей или две с Ctrl.');explain.setWordWrap(True)
        bottom.addWidget(explain,1);bottom.addWidget(self.compare);bottom.addWidget(self.open)
        self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.reload);self.search.textChanged.connect(lambda:self.delay.start(220))
        self.tree.itemSelectionChanged.connect(self.show_info);self.projects.currentIndexChanged.connect(self.fill);self.tree.itemDoubleClicked.connect(lambda *_:self.checkout())
    def reload(self):
        old=self.projects.currentData();self.projects.blockSignals(True);self.projects.clear();s='%'+self.search.text()+'%'
        for r in self.w.c.execute('select project,title,kind,max(id) as last from versions where title like ? or action like ? group by project order by last desc',(s,s)):
            self.projects.addItem({'file':'Каталог','pdf':'PDF','text':'Текст'}[r['kind']]+'  ·  '+Path(r['title']).name+'   №'+str(r['last']),r['project'])
        if old and self.projects.findData(old)>=0:self.projects.setCurrentIndex(self.projects.findData(old))
        self.projects.blockSignals(False);self.fill()
    def fill(self,*_):
        tree=self.tree;tree.blockSignals(True);tree.clear();nodes={};groups={};last=None
        rows=self.w.c.execute('select id,parent,branch,action,ts from versions where project=? order by id',(self.projects.currentData(),)).fetchall()
        counts={}
        for r in rows:counts[r['parent']]=counts.get(r['parent'],0)+1
        for r in rows:
            par=nodes.get(r['parent'])
            if par and counts[r['parent']]>1:
                key=(r['parent'],r['branch'])
                if key not in groups:
                    group=QTreeWidgetItem(par,[f"Ветка {r['branch']}   ·   от №{r['parent']}",''])
                    group.setFlags(Qt.ItemIsEnabled);group.setForeground(0,QColor('#9da4bd'));groups[key]=group
                root=groups[key]
            else:root=par.parent() if par else None
            node=QTreeWidgetItem(root or tree,[f"№{r['id']}  ·  Ветка {r['branch']}    {r['action']}",r['ts']])
            node.setData(0,Qt.UserRole,r['id']);node.setForeground(0,QColor(['#b9a5ff','#83e4c4','#ffbf86','#8acbff'][(r['branch']-1)%4]));nodes[r['id']]=node;last=node
        tree.expandAll();tree.blockSignals(False)
        if last:tree.setCurrentItem(last);tree.scrollToItem(last)
        else:self.show_info()
    def selected(self):
        return [fetch(self.w.c,item.data(0,Qt.UserRole)) for item in self.tree.selectedItems() if item.data(0,Qt.UserRole)]
    def show_info(self):
        items=self.selected();self.open.setEnabled(len(items)==1 and bool(items[0]['payload']));self.compare.setEnabled(len(items)==2 or len(items)==1 and items[0]['parent'] is not None)
        if not items:self.preview.setPlainText('Здесь появятся версии после правок в переводчике, сборки PDF или обнаружения изменений в каталоге.');return
        r=items[-1];msg=r['title']+'\n'+r['ts']+'   ·   '+r['action']
        if r['parent']:msg+=f"\nПредыдущая версия   №{r['parent']}"
        if len(items)==2:return self.diff()
        self.preview.setPlainText(msg+'\n\n'+(r['detail'] or '')+'\n\n'+'\n'.join(lines(r))[:100000])
    def diff(self):
        items=sorted(self.selected(),key=lambda x:x['id'])
        if len(items)==1:items.insert(0,fetch(self.w.c,items[0]['parent']))
        if len(items)!=2 or not items[0]:return
        a,b=items
        def content(r):return ((r['detail'] or '').splitlines()+lines(r))[:4000]
        diff=difflib.unified_diff(content(a),content(b),fromfile='№'+str(a['id']),tofile='№'+str(b['id']),lineterm='')
        self.preview.setPlainText('Сравнение первых 4 000 строк   ·   − убрано   + добавлено\n\n'+('\n'.join(diff)[:180000] or 'Строки совпадают.'))
    def checkout(self):
        items=self.selected()
        if len(items)!=1:return
        try:restore(self.w,items[0])
        except Exception as e:QMessageBox.warning(self,'История',str(e))

