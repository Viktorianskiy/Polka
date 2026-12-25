from pathlib import Path
import json,datetime,os,sqlite3
SCHEMA="""
CREATE TABLE IF NOT EXISTS journal(
 seq INTEGER PRIMARY KEY,ts TEXT DEFAULT (datetime('now','localtime')),action TEXT,
 source TEXT,detail TEXT,output TEXT,drive TEXT);
CREATE INDEX IF NOT EXISTS history_source ON journal(source);
CREATE TRIGGER IF NOT EXISTS change_v3 AFTER UPDATE OF body,note,name,stamp ON files
WHEN OLD.stamp IS NOT NEW.stamp OR OLD.size IS NOT NEW.size OR OLD.note IS NOT NEW.note OR OLD.body IS NOT NEW.body
BEGIN
 INSERT INTO journal(action,source,detail,output,drive) VALUES(
 CASE WHEN OLD.note IS NOT NEW.note THEN 'Описание' ELSE 'Новая версия' END,
 NEW.path,printf('Размер в байтах  %d → %d%sИзменён  %s → %s%sТема  %s → %s%sОписание  %s → %s',OLD.size,NEW.size,char(10),OLD.dt,NEW.dt,char(10),OLD.topic,NEW.topic,char(10),OLD.note,NEW.note),'',NEW.d);
END;
CREATE TRIGGER IF NOT EXISTS removed_v3 AFTER DELETE ON files BEGIN
 INSERT INTO journal(action,source,detail,output,drive) VALUES('Убран из каталога',OLD.path,printf('Размер  %d Б%sИзменён  %s',OLD.size,char(10),OLD.dt),'',OLD.d);
END;
"""
def metadata(p):
    p=Path(p);st=p.stat()
    val={'Файл':str(p),'Размер':f'{st.st_size:,} Б','Изменён':datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M:%S')}
    try:
        if p.suffix.lower()=='.pdf':
            from pypdf import PdfReader
            import io
            doc=PdfReader(io.BytesIO(p.read_bytes()))
            for k,v in (doc.metadata or {}).items():val[str(k).strip('/')]=str(v)[:512]
        elif p.suffix.lower() in ('.docx','.xlsx','.pptx'):
            import zipfile
            from defusedxml.ElementTree import fromstring
            with zipfile.ZipFile(p) as z:
                if z.getinfo('docProps/core.xml').file_size<1000000:
                    for el in fromstring(z.read('docProps/core.xml')):val[el.tag.split('}')[-1]]=(el.text or '')[:512]
        elif p.suffix.lower() in ('.jpeg','.jpg','.png','.tiff','.webp'):
            from PIL import Image,ExifTags
            with Image.open(p) as im:
                for k,v in im.getexif().items():
                    if not isinstance(v,bytes):val[ExifTags.TAGS.get(k,str(k))]=str(v)[:250]
    except Exception:pass
    return '\n'.join(str(k)+'    '+str(v) for k,v in val.items())
def log(c,action,source='',detail='',output='',drive=''):
    with c:c.execute('insert into journal(action,source,detail,output,drive) values(?,?,?,?,?)',(action,str(source),str(detail),str(output),drive))

