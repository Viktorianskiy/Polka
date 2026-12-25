"""Read-only public release checks. No GitHub credentials or file uploads."""
from pathlib import Path
import hashlib, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time
from urllib.request import build_opener, Request, HTTPRedirectHandler
from urllib.parse import urlsplit
from urllib.error import HTTPError
from PySide6.QtCore import QThread, Signal, QTimer, QObject, Qt
from PySide6.QtWidgets import QMessageBox, QProgressDialog, QInputDialog
import core,versions
from release_info import VERSION, REPOSITORY, REPO_ID
ASSET='Polka.exe'
HOSTS={'api.github.com','github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}
def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def validate(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.hostname not in HOSTS or u.port not in (443,None) or u.username or u.password:
        raise ValueError('Недопустимый адрес обновления.')
class Redirects(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,url):
        validate(url)
        return super().redirect_request(req,fp,code,msg,headers,url)
def get(url):
    validate(url)
    return build_opener(Redirects()).open(Request(url,headers={'User-Agent':'PolkaDesktop','Accept':'application/vnd.github+json' if url.startswith('https://api.github.com/') else 'application/octet-stream'}),timeout=25)
def api(path):
    with get('https://api.github.com/repos/'+REPOSITORY+path) as r:
        return json.loads(r.read(2_000_000))
def number(tag):
    if not re.fullmatch(r'v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)',tag):raise ValueError('Неподдерживаемая версия.')
    return tuple(map(int,tag.removeprefix('v').split('.')))
def latest():
    if not REPOSITORY or not REPO_ID:raise ValueError('Для этой сборки ещё не опубликован источник обновлений GitHub.')
    source=api('')
    if source.get('id')!=REPO_ID or source.get('full_name','').lower()!=REPOSITORY.lower():raise ValueError('Источник обновлений изменился.')
    try:r=api('/releases/latest')
    except HTTPError as e:
        if e.code==404:return None
        raise
    tag=r['tag_name']
    if r['prerelease'] or r['draft'] or number(tag)<=number(VERSION):return None
    url=f'https://github.com/{REPOSITORY}/releases/download/{tag}/{ASSET}'
    for a in r['assets']:
        if a['name']==ASSET and a['state']=='uploaded' and a['browser_download_url']==url:
            sig=a.get('digest') or ''
            if re.fullmatch('sha256:[0-9a-f]{64}',sig) and 0<a['size']<2**31:
                return dict(tag=tag,url=url,hash=sig.split(':')[1],size=a['size'],notes=(r.get('body') or '')[:1100])
    raise ValueError('Релиз не содержит проверенного файла Polka.exe.')
def backup(home,target):
    target.mkdir(parents=True,exist_ok=False)
    src=sqlite3.connect((home/'catalog.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
    dst=sqlite3.connect(target/'catalog.sqlite')
    try:
        src.backup(dst,pages=512)
        if dst.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('Резервная копия базы не прошла проверку.')
    finally:src.close();dst.close()
    if (home/'style.ini').is_file():shutil.copy2(home/'style.ini',target/'style.ini')
def download(release,path,stop,progress):
    checksum=hashlib.sha256();size=0
    with get(release['url']) as r,path.open('xb') as f:
        while True:
            if stop():raise InterruptedError
            chunk=r.read(1024*512)
            if not chunk:break
            size+=len(chunk)
            if size>release['size']:raise ValueError('Неверный размер файла.')
            f.write(chunk);checksum.update(chunk);progress(int(size*90/release['size']))
    if size!=release['size'] or checksum.hexdigest()!=release['hash']:
        raise ValueError('Контрольная сумма не совпала. Установка отменена.')
class Task(QThread):
    percent=Signal(int)
    def __init__(self,release=None):
        super().__init__();self.release=release;self.result=None;self.error=None
    def run(self):
        try:
            if self.release is None:self.result=latest();return
            exe=Path(sys.executable).resolve()
            stage=Path(tempfile.mkdtemp(prefix='.polka-update-',dir=exe.parent))
            try:
                download(self.release,stage/ASSET,self.isInterruptionRequested,self.percent.emit)
                helper=Path(__file__).with_name('ApplyUpdate.exe')
                shutil.copyfile(helper,stage/'ApplyUpdate.exe')
                old=digest(exe)
                if self.isInterruptionRequested():raise InterruptedError
                self.percent.emit(94)
                backup(core.HOME,core.HOME/'backups'/(VERSION+'-'+str(time.time_ns())))
                self.result=(stage,old)
            except Exception:
                for f in (stage/ASSET,stage/'ApplyUpdate.exe'):f.unlink(missing_ok=True)
                stage.rmdir();raise
        except Exception as e:self.error=e
class Updates(QObject):
    def __init__(self,w,live):
        super().__init__(w);self.w=w;self.task=None;self.installing=False;self.found=None;self.manual=False
        w.tray.menu.addAction('Обновления GitHub…',self.manual_check)
        self.clock=QTimer(self);self.clock.timeout.connect(self.check)
        global REPOSITORY, REPO_ID
        if not REPOSITORY and live:
            saved=str(w.settings.value('githubProject',''))
            if re.fullmatch(r'[A-Za-z0-9-]+/Polka',saved,re.I):
                REPOSITORY=saved;REPO_ID=int(w.settings.value('githubID',0))
        if live and REPOSITORY:
            self.clock.start(12*3600*1000);QTimer.singleShot(17000,self.check)
    def manual_check(self):
        global REPOSITORY, REPO_ID
        self.w.tray.open()
        if not REPOSITORY:
            link,ok=QInputDialog.getText(self.w,'Источник обновлений','Локальная сборка. Вставьте проверенную ссылку на ваш репозиторий GitHub вида https://github.com/владелец/Polka')
            if not ok:return
            match=re.fullmatch(r'https://github\.com/([a-zA-Z0-9-]+/Polka)/?',link.strip(),re.I)
            if not match:return QMessageBox.warning(self.w,'Источник обновлений','Нужна ссылка на репозиторий Polka на github.com.')
            try:
                with get('https://api.github.com/repos/'+match[1]) as resp:meta=json.load(resp)
                if meta['full_name'].lower()!=match[1].lower() or meta['private'] or not int(meta['id']):raise ValueError()
            except Exception:return QMessageBox.warning(self.w,'Источник обновлений','Не удалось подтвердить публичный репозиторий.')
            if QMessageBox.question(self.w,'Источник обновлений','Доверять выпускам '+meta['full_name']+'? Владелец репозитория может публиковать исполняемые программы. Выбирайте только свой проверенный проект.',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            REPOSITORY=meta['full_name'];REPO_ID=int(meta['id'])
            self.w.settings.setValue('githubProject',REPOSITORY);self.w.settings.setValue('githubID',REPO_ID);self.w.settings.sync()
            self.clock.start(12*3600*1000)
        if self.found:self.offer()
        else:self.check(True)
    def check(self,manual=False):
        if self.installing or self.w.tray.exiting:return
        if self.task:
            self.manual|=manual;return
        self.manual=manual;self.w.update_btn.setText('Проверяю…')
        self.task=Task();self.task.finished.connect(self.done);self.task.start()
    def done(self):
        task=self.task;self.task=None;task.deleteLater()
        self.w.update_btn.setText('Обновления')
        if task.error:
            if self.manual:QMessageBox.information(self.w,'Обновления GitHub','Не удалось проверить релиз. Текущая версия продолжит работу.\n'+str(task.error)[:200])
            return
        self.found=task.result
        if not self.found:
            if self.manual:QMessageBox.information(self.w,'Обновления GitHub',f'Установлена Полка {VERSION}. Новых стабильных версий нет.')
            return
        self.w.update_btn.setText('Доступна '+self.found['tag'])
        if self.w.isVisible():self.offer()
        else:self.w.tray.icon.showMessage('Обновление Полки',self.found['tag']+' доступна. Откройте «Обновления» на главной странице.')
    def offer(self):
        w=self.w;r=self.found
        if self.installing or w.tray.exiting:return
        if w.worker or any(x.job for x in w.areas):
            if self.manual:QMessageBox.information(w,'Обновление','Завершите текущую обработку и повторите проверку.')
            return
        if not getattr(sys,'frozen',False):
            QMessageBox.information(w,'Обновление','Автоустановка доступна в собранном EXE.');return
        box=QMessageBox(w);box.setWindowTitle('Обновление Полки');box.setTextFormat(Qt.PlainText)
        box.setText(f"Полка {VERSION} → {r['tag']}   ·   {r['size']/1e6:.0f} МБ\nGitHub · {REPOSITORY}")
        box.setInformativeText(r['notes']+'\n\nСохраню версии документов и резервную копию базы и настроек. Программа перезапустится. Обновить сейчас?')
        yes=box.addButton('Обновить',QMessageBox.AcceptRole);later=box.addButton('Позже',QMessageBox.RejectRole);box.setDefaultButton(later);box.exec()
        if box.clickedButton()!=yes:return
        try:
            w.trans.flush();w.settings.sync()
            self.resume=[w.stack.currentIndex(),w.trans.head,w.pdf.head]
            self.installing=True;self.progress=QProgressDialog('Загрузка с GitHub…','Отмена',0,100,w)
            self.progress.setWindowModality(Qt.ApplicationModal);self.progress.setAutoClose(False);self.progress.setMinimumDuration(0)
            self.task=Task(r);self.task.percent.connect(self.show_percent)
            self.progress.canceled.connect(self.task.requestInterruption);self.task.finished.connect(self.finish);self.task.start()
        except Exception as e:self.installing=False;QMessageBox.warning(w,'Обновление',str(e))
    def show_percent(self,n):
        if n>90:self.progress.setLabelText('Резервное копирование…')
        self.progress.setValue(n)
    def finish(self):
        task=self.task;self.task=None;task.deleteLater();self.progress.reset();self.installing=False
        try:
            if task.error:raise task.error
            if task.isInterruptionRequested():raise InterruptedError
            stage,old=task.result
            self.w.settings.setValue('resume_after_update',json.dumps(self.resume));self.w.settings.sync()
            subprocess.Popen([str(stage/'ApplyUpdate.exe'),str(os.getpid()),sys.executable,self.found['hash'],old],cwd=stage,env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'),creationflags=subprocess.CREATE_NO_WINDOW)
            self.w.tray.quit()
        except InterruptedError:pass
        except Exception as e:QMessageBox.warning(self.w,'Обновление','Не удалось установить обновление.\n'+str(e)[:250])
def resume(w):
    if len(sys.argv)!=3 or sys.argv[1]!='--updated':return
    ready=Path(sys.argv[2])
    if ready.name!='started' or not ready.parent.name.startswith('.polka-update-') or ready.parent.parent.resolve()!=Path(sys.executable).resolve().parent:return
    try:
        page,text,pdf=json.loads(w.settings.value('resume_after_update','[0,null,null]'))
        for head in (text,pdf):
            if head:
                row=versions.fetch(w.c,head)
                if row:versions.restore(w,row)
        w.switch(page)
        w.settings.remove('resume_after_update');w.settings.sync()
    except Exception:w.switch(0)
    ready.touch(exist_ok=False)

