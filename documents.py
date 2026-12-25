from pathlib import Path
import tempfile,subprocess,io,os,re,shutil,zipfile,asyncio,datetime,threading,uuid,contextlib
from xml.sax.saxutils import escape
from PIL import Image,ImageOps
from pypdf import PdfReader,PdfWriter
from pypdf.generic import DictionaryObject,IndirectObject,ArrayObject
import core

def write_new(dest,data):
    dest=Path(dest)
    tmp=dest.parent/('.polka-'+uuid.uuid4().hex+'.tmp')
    try:
        with tmp.open('xb') as f:f.write(data)
        tmp.rename(dest)
    finally:tmp.unlink(missing_ok=True)
def clean_writer(w):
    w.metadata=None
    for obj in w._objects:
        if isinstance(obj,DictionaryObject):
            for k in ('/Metadata','/PieceInfo','/LastModified','/CreationDate','/ModDate','/Creator','/Producer','/Author','/Keywords','/Subject','/Title','/AA','/OpenAction','/JavaScript','/JS','/EmbeddedFiles','/AF','/Thumb'):
                obj.pop(k,None)
            if '/Subtype' in obj and '/Rect' in obj:
                for k in ('/T','/M','/Subj','/NM','/RC'):obj.pop(k,None)
    w.compress_identical_objects(remove_duplicates=False,remove_unreferenced=True)
    stream=io.BytesIO();w.write(stream);return stream.getvalue()
def assemble(refs,stop=lambda:False):
    w=PdfWriter();docs={}
    for path,index,angle in refs:
        if stop():raise InterruptedError
        if path not in docs:docs[path]=PdfReader(io.BytesIO(Path(path).read_bytes()))
        page=w.add_page(docs[path].pages[index],excluded_keys=['/Metadata','/PieceInfo','/AA','/Thumb'])
        if angle:page.rotate(angle)
    return clean_writer(w)
def strip_pdf(data):
    reader=PdfReader(io.BytesIO(data));w=PdfWriter()
    for pg in reader.pages:w.add_page(pg)
    return clean_writer(w)
def words_file(pages):
    parts=[]
    for i,txt in enumerate(pages):
        if i:parts.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        for line in txt.splitlines() or ['']:
            text=escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',line))
            parts.append('<w:p><w:pPr><w:spacing w:after="0"/></w:pPr><w:r><w:t xml:space="preserve">'+text+'</w:t></w:r></w:p>')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        def add(key,value):
            z.writestr(zipfile.ZipInfo(key,(1980,1,1,0,0,0)),value.encode('utf8'),compress_type=zipfile.ZIP_DEFLATED)
        add('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        add('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        add('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join(parts)+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="900" w:bottom="900" w:left="900" w:right="900"/></w:sectPr></w:body></w:document>')
    return out.getvalue()
def libre(path,target):
    exe=next((Path(os.environ[key])/'LibreOffice/program/soffice.com' for key in ('ProgramFiles','ProgramFiles(x86)') if key in os.environ and (Path(os.environ[key])/'LibreOffice/program/soffice.com').is_file()),None)
    if not exe:raise ValueError('Для конвертации Word установите LibreOffice.')
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);prof=root/'profile';(prof/'user').mkdir(parents=True)
        (prof/'user'/'registrymodifications.xcu').write_text('<oor:items xmlns:oor="http://openoffice.org/2001/registry"><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item></oor:items>',encoding='utf8')
        src=root/('input'+path.suffix.lower())
        if path.suffix.lower() in ('.txt','.md'):src=root/'input.docx';src.write_bytes(words_file([core.decode(path.read_bytes())[0]]))
        else:shutil.copyfile(path,src)
        proc=subprocess.run([str(exe),'-env:UserInstallation='+prof.as_uri(),'--headless','--nologo','--nodefault','--norestore','--convert-to','pdf','--outdir',str(root),str(src)],cwd=root,capture_output=True,timeout=150,creationflags=subprocess.CREATE_NO_WINDOW)
        result=root/'input.pdf'
        if proc.returncode or not result.exists():raise ValueError('LibreOffice не смог открыть документ. Проверьте формат и пароль.')
        target.write_bytes(result.read_bytes())
def prepare(path,root):
    path=Path(path);e=path.suffix[1:].lower();dest=Path(root)/(uuid.uuid4().hex+'.pdf')
    if e=='pdf':shutil.copyfile(path,dest)
    elif e in core.IMAGES:
        with Image.open(path) as src:
            frames=[]
            for i in range(getattr(src,'n_frames',1)):
                src.seek(i);im=ImageOps.exif_transpose(src).convert('RGBA')
                base=Image.new('RGB',im.size,'white');base.paste(im,mask=im.getchannel('A'));frames.append(base)
            frames[0].save(dest,format='PDF',resolution=150,save_all=True,append_images=frames[1:])
    else:libre(path,dest)
    r=PdfReader(io.BytesIO(dest.read_bytes()))
    if r.is_encrypted and not r.decrypt(''):raise ValueError('Для защищённого PDF требуется копия без пароля.')
    if len(r.pages)==0:raise ValueError('Нет страниц.')
    return [(dest,i,0) for i in range(len(r.pages))]
def render(ref,edge=1350,as_text=False):
    path,index,angle=ref
    with core.PDF_LOCK,core.pdf.PdfDocument(str(path)) as doc:
        page=doc[index]
        try:
            if as_text:
                tp=page.get_textpage()
                try:
                    txt=tp.get_text_bounded()
                    if txt.strip():return txt
                finally:tp.close()
            scale=edge/max(page.get_size())
            bitmap=page.render(scale=scale,rotation=angle)
            try:im=bitmap.to_pil().convert('RGB').copy()
            finally:bitmap.close()
        finally:page.close()
    if as_text:return asyncio.run(core.recognize(im))
    return im
def encode_image(im,fmt):
    out=io.BytesIO();im=im.convert('RGB');im.info.clear();im.save(out,format=fmt,quality=94);return out.getvalue()
def convert(refs,fmt,dest,stop,report,edge=2400):
    dest=Path(dest)
    if not refs:raise ValueError('Добавьте страницы.')
    if fmt=='PDF':data=assemble(refs,stop)
    else:
        pages=[]
        for i,ref in enumerate(refs,1):
            if stop():raise InterruptedError
            report(f'Страница {i} из {len(refs)}')
            if fmt in ('DOCX','TXT'):pages.append(render(ref,2200,True))
            else:
                data=encode_image(render(ref,edge),fmt)
                if len(refs)>1:
                    write_new(dest.with_name(f'{dest.stem}-{i:03d}'+dest.suffix),data)
        if fmt in ('DOCX','TXT'):
            if not any(t.strip() for t in pages):raise ValueError('Текст не распознан. Выберите экспорт изображений.')
            data=words_file(pages) if fmt=='DOCX' else '\n\n'.join(pages).encode('utf8')
        elif len(refs)>1:return
    if stop():raise InterruptedError
    write_new(dest,data)


