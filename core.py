import os,sys,re,io,sqlite3,zlib,time,datetime,asyncio,zipfile,threading,functools,ctypes
from pathlib import Path
import win32api,win32file,snowballstemmer
from PIL import Image,ImageOps,ImageDraw,ImageFont
import pypdfium2 as pdf
from defusedxml.ElementTree import fromstring
from striprtf.striprtf import rtf_to_text
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat
from winrt.windows.storage.streams import DataWriter
PDF_LOCK=threading.RLock()
HOME=Path(os.environ['LOCALAPPDATA'])/'PolkaArchive'
PLAIN=set('txt md csv tsv log ini json xml html htm yaml yml py js css sql tex srt cfg'.split())
OFFICE=set('docx xlsx pptx odt ods odp rtf'.split())
IMAGES=set('jpg jpeg png bmp tif tiff webp'.split())
TOPICS={'Договоры':'договор контракт аренда соглашение сделка','Финансы':'счет оплата чек платеж деньги банк выписка квитанция налог зарплата','Здоровье':'врач диагноз анализы рецепт медицинский больница','Личные документы':'паспорт снилс свидетельство инн','Учёба':'учеба диплом курсовая лекция экзамен школа','Работа':'работа проект отчет смета резюме задание','Жильё':'квартира дом жилье недвижимость жкх'}
def volume(root):
    name,s,*_=win32api.GetVolumeInformation(root)
    return win32file.GetVolumeNameForVolumeMountPoint(root)+str(s),name
def devices():
    result={}
    for root in win32api.GetLogicalDriveStrings().strip('\0').split('\0'):
        try:
            if win32file.GetDriveType(root) in (2,3,5,6):
                k,n=volume(root)
                result[k]=(root,n)
        except Exception: pass
    return result
def db():
    HOME.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(HOME/'catalog.sqlite',timeout=5)
    c.row_factory=sqlite3.Row
    c.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS drives(id TEXT PRIMARY KEY,name TEXT);
    CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,d TEXT,path TEXT,name TEXT,dt TEXT,stamp INTEGER,size INTEGER,kind TEXT,topic TEXT,note TEXT,body BLOB,preview BLOB,status TEXT,seen INTEGER,UNIQUE(d,path));
    CREATE TABLE IF NOT EXISTS vectors(fid INTEGER PRIMARY KEY, vec BLOB);
    CREATE TRIGGER IF NOT EXISTS vector_del AFTER DELETE ON files BEGIN DELETE FROM vectors WHERE fid=old.id; END;
    CREATE TRIGGER IF NOT EXISTS vector_change AFTER UPDATE OF body,note,name ON files BEGIN DELETE FROM vectors WHERE fid=old.id; END;
    CREATE INDEX IF NOT EXISTS dates ON files(dt);
    CREATE VIRTUAL TABLE IF NOT EXISTS idx USING fts5(meta,words,content='',contentless_delete=1);
    """)
    import history
    c.executescript(history.SCHEMA)
    import versions
    c.executescript(versions.SCHEMA)
    return c
local=threading.local()
@functools.lru_cache(50000)
def stem(w):
    if not hasattr(local,'ru'): local.ru=snowballstemmer.stemmer('russian')
    return local.ru.stemWord(w) if 'а'<=w[0]<='я' and len(w)>3 else w
def tokens(s):
    return re.findall('[a-zа-я0-9]+',s.lower().replace('ё','е'))
def terms(s):
    return ' '.join(dict.fromkeys(stem(w[:80]) for w in tokens(s)))
def classify(s,kind):
    ws=set(terms(s[:30000]).split())
    scores={k:len(ws.intersection(terms(v).split())) for k,v in TOPICS.items()}
    return max(scores,key=scores.get) if any(scores.values()) else kind
def index(c,i,body=None):
    f=c.execute('select * from files where id=?',(i,)).fetchone()
    if body is None: body=zlib.decompress(f['body']).decode() if f['body'] else ''
    c.execute('delete from idx where rowid=?',(i,))
    c.execute('insert into idx(rowid,meta,words) values(?,?,?)',(i,terms(' '.join(f[k] for k in ('path','note','dt','topic','kind'))),terms(body)))
STOP=set('найди найти покажи где мне есть все документ документа документы файл файлы такой такая этот то вот про по на от за в из с и или к у для который котором содержит содержится содержат текст текстом слово слова со словами примерно о об год года году за'.split())
def query(c,q,d='',year='',topic='',start='',end='',limit=400,offset=0):
    args=[]; cond=[]; join=''; order='dt desc'
    for col,val in [('d=',d),('substr(dt,1,4)=',year),('topic=',topic),('dt>=',start),('dt<=',end)]:
        if val: cond.append(col+'?');args.append(val)
    words=[stem(w[:80]) for w in tokens(q) if w not in STOP]
    if words:
        join=' join idx on idx.rowid=f.id'
        cond.append('idx match ?')
        args.append(' AND '.join('"'+w+'"*' for w in words[:30]))
        order='bm25(idx,5,1),dt desc'
    return c.execute('select f.id,d,path,f.name,dt,size,kind,topic,status,drives.name as drive from files f join drives on drives.id=d'+join+(' where '+' and '.join(cond) if cond else '')+' order by '+order+' limit ? offset ?',[*args,limit,offset]).fetchall()
def decode(b):
    enc='utf-16' if b.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig' if b.startswith(b'\xef\xbb\xbf') else 'utf-8'
    try: return b.decode(enc),enc
    except UnicodeError: return b.decode('cp1251',errors='replace'),'cp1251'
def office(p,e):
    if e=='rtf': return rtf_to_text(p.read_bytes().decode('latin1'),encoding='cp1251',errors='ignore')
    with zipfile.ZipFile(p) as z:
        if sum(x.file_size for x in z.infolist())>100_000_000: raise ValueError('Большой архив')
        def tag(x):return x.tag.split('}')[-1]
        def content(x):return ''.join(t.text or '' for t in x.iter() if tag(t)=='t')
        shared=[]; lines=[]
        if e=='xlsx' and 'xl/sharedStrings.xml' in z.namelist():
            shared=[content(x) for x in fromstring(z.read('xl/sharedStrings.xml'))]
        for n in sorted(z.namelist(),key=lambda x:int((re.findall(r'\d+',x) or ['0'])[-1])):
            if not re.fullmatch(r'word/(document|header\d+|footer\d+|footnotes)\.xml|ppt/slides/slide\d+\.xml|xl/worksheets/sheet\d+\.xml|content\.xml',n):continue
            for x in fromstring(z.read(n)).iter():
                if tag(x)=='row' and e=='xlsx':
                    cells=[]
                    for cell in x:
                        v=next((v.text for v in cell if tag(v)=='v'),None)
                        cells.append(shared[int(v)] if v and cell.get('t')=='s' else v or content(cell))
                    lines.append('  |  '.join(cells))
                elif tag(x) in ('p','h'):lines.append(''.join(x.itertext()) if e.startswith('o') else content(x))
        return '\n'.join(lines)
async def recognize(im):
    engine=OcrEngine.try_create_from_language(Language('ru')) or OcrEngine.try_create_from_user_profile_languages()
    if not engine: raise ValueError('Нет языка OCR')
    im=im.convert('RGBA')
    writer=DataWriter()
    writer.write_bytes(im.tobytes('raw','BGRA'))
    bitmap=SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(),BitmapPixelFormat.BGRA8,*im.size)
    try:
        result=await engine.recognize_async(bitmap)
        return '\n'.join(line.text for line in result.lines)
    finally: bitmap.close()
def thumb(im):
    im=im.copy();im.thumbnail((820,1150))
    out=io.BytesIO();im.convert('RGB').save(out,'JPEG',quality=74)
    return out.getvalue()
def page_image(body):
    import textwrap
    im=Image.new('RGB',(800,1080),'white')
    draw=ImageDraw.Draw(im);font=ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'arial.ttf'),20)
    lines=[]
    for line in body[:5000].splitlines():
        lines+=textwrap.wrap(line,64) or ['']
        if len(lines)>36:break
    draw.multiline_text((38,34),'\n'.join(lines[:36]),font=font,fill='#202631',spacing=8)
    return thumb(im)
def extract(p,e,stop):
    parts=[];preview=None;status='';ocr=False
    if e in PLAIN: parts=[decode(p.read_bytes()[:4000000])[0]]
    elif e in OFFICE: parts=[office(p,e)]
    elif e in IMAGES:
        with Image.open(p) as src:
            if src.width*src.height>60000000:raise ValueError('Слишком много пикселей')
            for i in range(min(80,getattr(src,'n_frames',1))):
                if stop():break
                src.seek(i);im=ImageOps.exif_transpose(src);im.thumbnail((2400,2400))
                if not i:preview=thumb(im)
                parts.append(asyncio.run(recognize(im)));ocr=True
            if getattr(src,'n_frames',1)>80:status='Первые 80 кадров'
    elif e=='pdf':
        with PDF_LOCK,pdf.PdfDocument(str(p)) as doc:
            for i in range(min(200,len(doc))):
                if stop():break
                pg=doc[i];tp=pg.get_textpage();s=tp.get_text_bounded();tp.close()
                if not i or len(s.strip())<18:
                    im=pg.render(scale=min(4,2100/max(pg.get_size()))).to_pil().copy()
                    if not i:preview=thumb(im)
                    if len(s.strip())<18:
                        s=asyncio.run(recognize(im)) or s;ocr=True
                parts.append(s);pg.close()
                if sum(map(len,parts))>1000000:break
            if len(doc)>len(parts):status=f'Первые {len(parts)} стр.'
    else:return '',None,'Только свойства'
    body='\n'.join(parts).replace('\0','').strip()
    if len(body)>1000000:status='Первый миллион символов'
    if body and not preview:preview=page_image(body)
    return body[:1000000],preview,status or ('OCR' if body and ocr else 'Текст' if body else 'Текст не найден')


def kindof(e):
    if e in PLAIN|OFFICE|{'pdf'}:return 'Документы'
    if e in IMAGES|{'heic','gif','raw','cr2','svg'}:return 'Изображения'
    if e in {'mp4','mkv','avi','mov','webm','mts'}:return 'Видео'
    if e in {'mp3','wav','ogg','aac','flac','m4a'}:return 'Аудио'
    if e in {'zip','7z','rar','tar','gz'}:return 'Архивы'
    return 'Прочее'
def scan(d,root,stop,progress):
    c=db();run=time.time_ns();count=errors=0;last=0
    def available():return os.path.isdir(root) if d.startswith("remote-") else volume(root)[0]==d
    def error(ex):
        nonlocal errors
        errors+=1
    try:
        if not available():raise ValueError('Носитель отключён')
        for folder,dirs,files in os.walk(root,onerror=error):
            if stop():break
            def safe(n):
                path=Path(folder)/n
                try:return (not d.startswith('remote-') or not (path.lstat().st_file_attributes & 0x480006)) and path!=HOME and path!=Path(getattr(sys,'_MEIPASS',HOME)) and not n.lower().startswith(('polka-pages-','polka-setup-')) and n.lower() not in ('$recycle.bin','system volume information','.polka-trash') and not (path.lstat().st_file_attributes & 0x1400)
                except OSError as ex:error(ex);return False
            dirs[:]=[n for n in dirs if safe(n)]
            for name in files:
                if stop():break
                if not safe(name):continue
                p=Path(folder)/name
                rel=str(p.relative_to(root))
                if time.monotonic()-last>.6:
                    c.commit();last=time.monotonic()
                    if not available():raise ValueError('Носитель отключён')
                    progress(count,errors,rel)
                try:
                    stat=p.stat()
                    old=c.execute('select id,stamp,size,status from files where d=? and path=?',(d,rel)).fetchone()
                    if old and old['stamp']==stat.st_mtime_ns and old['size']==stat.st_size and not old['status'].startswith('Ошибка'):
                        c.execute('update files set seen=? where id=?',(run,old['id']))
                    else:
                        e=p.suffix[1:].lower();kind=kindof(e)
                        body='';pic=None;status='Больше 150 МБ'
                        if stat.st_size<=150000000:
                            try:body,pic,status=extract(p,e,stop)
                            except Exception as ex:status='Ошибка чтения · '+type(ex).__name__;errors+=1
                        if stop():break
                        dt=datetime.datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')
                        topic=classify(rel+' '+body[:30000],kind)
                        i=c.execute("""insert into files(d,path,name,dt,stamp,size,kind,topic,note,body,preview,status,seen)
                        values(?,?,?,?,?,?,?,?,'',?,?,?,?) on conflict(d,path) do update set dt=excluded.dt,stamp=excluded.stamp,size=excluded.size,kind=excluded.kind,topic=excluded.topic,body=excluded.body,preview=excluded.preview,status=excluded.status,seen=excluded.seen returning id""",
                        (d,rel,name,dt,stat.st_mtime_ns,stat.st_size,kind,topic,zlib.compress(body.encode(),6) if body else None,pic,status,run)).fetchone()[0]
                        index(c,i,body)
                    count+=1
                    if count%250==0:c.commit()
                except (OSError,ValueError,OverflowError) as ex:error(ex)
        if not stop() and available() and not errors:
            c.execute('delete from idx where rowid in (select id from files where d=? and seen<>?)',(d,run))
            c.execute('delete from files where d=? and seen<>?',(d,run))
        c.commit()
        return count,errors
    finally:c.close()




