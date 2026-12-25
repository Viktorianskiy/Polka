import core,win32crypt,tempfile,time,os,json,datetime,zlib,hashlib,base64,secrets,webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.parse import urlencode,urlsplit,parse_qs,quote
from urllib.request import build_opener,Request,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
YA='https://cloud-api.yandex.net/v1/disk/resources'
GD='https://www.googleapis.com/drive/v3/files'
GS='https://storage.googleapis.com/storage/v1/b/'
SCOPES=['cloud_api:disk.read','https://www.googleapis.com/auth/drive.readonly','https://www.googleapis.com/auth/devstorage.read_only']
PROVIDERS=['Яндекс Диск','Google Диск','Google Cloud Storage','Сетевая папка Windows']
def save(d,cfg):
    payload=win32crypt.CryptProtectData(json.dumps(cfg).encode(),'Polka',None,None,None,1)
    target=core.HOME/(d+'.dat');tmp=target.with_suffix('.tmp')
    tmp.write_bytes(payload);os.replace(tmp,target)
def load(d):
    return json.loads(win32crypt.CryptUnprotectData((core.HOME/(d+'.dat')).read_bytes(),None,None,None,1)[1])
class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urlsplit(newurl).scheme!='https' or req.data is not None:raise ValueError('Перенаправление отклонено')
        return Request(newurl)
def request(url,auth='',params=None,post=None):
    if urlsplit(url).scheme!='https':raise ValueError('Требуется HTTPS')
    if params:url+='?'+urlencode(params)
    req=Request(url,data=urlencode(post).encode() if post else None)
    if auth:req.add_unredirected_header('Authorization',auth)
    try:return build_opener(Redirect()).open(req,timeout=30)
    except HTTPError as ex:raise ValueError(f'HTTP {ex.code}. Проверьте права чтения и авторизацию.') from None
    except (TimeoutError,URLError):raise ValueError('Нет ответа от облака. Сохранённый каталог доступен.') from None
def api(*args,**kwargs):
    with request(*args,**kwargs) as res:return json.load(res)
def login(cfg,stop,report,silent=False):
    if silent and not (cfg.get('session') or cfg.get('refresh') or (cfg.get('access') and cfg.get('expires',0)>time.time()+90)):
        raise ValueError('Нужно обновить доступ вручную.')
    if cfg.get('browser'):
        import bridge
        return bridge.browser(cfg,stop,report)
    k=cfg['kind'];ya=k==0
    if cfg.get('access') and cfg['expires']>time.time()+90:return
    post={'client_id':cfg['client']}
    if cfg.get('secret'):post['client_secret']=cfg['secret']
    if cfg.get('refresh'):
        post.update(grant_type='refresh_token',refresh_token=cfg['refresh'])
    else:
        state=secrets.token_urlsafe(30);verifier=secrets.token_urlsafe(56)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        result={}
        class Handler(BaseHTTPRequestHandler):
            timeout=4
            def log_message(self,*a):pass
            def do_GET(self):
                u=urlsplit(self.path);q=parse_qs(u.query)
                if u.path!='/' or q.get('state')!=[state]:self.send_error(400);return
                result['code']=q.get('code',[''])[0]
                self.send_response(200);self.send_header('Content-Type','text/plain; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers()
                self.wfile.write('Можно закрыть вкладку и вернуться в Полку.'.encode())
        with HTTPServer(('127.0.0.1',48768 if ya else 0),Handler) as server:
            server.timeout=.4
            uri=f'http://127.0.0.1:{server.server_port}/'
            args=dict(client_id=cfg['client'],redirect_uri=uri,response_type='code',scope=SCOPES[k],state=state,code_challenge=challenge,code_challenge_method='S256')
            if not ya:args.update(access_type='offline',prompt='consent')
            url=('https://oauth.yandex.ru/authorize' if ya else 'https://accounts.google.com/o/oauth2/v2/auth')+'?'+urlencode(args)
            report('Войдите в аккаунт в открывшемся браузере…')
            if not webbrowser.open(url):raise ValueError('Не удалось открыть браузер.')
            deadline=time.monotonic()+240
            while not result and not stop() and time.monotonic()<deadline:server.handle_request()
            if not result.get('code'):raise ValueError('Вход не завершён.')
            post.update(grant_type='authorization_code',code=result['code'],code_verifier=verifier,redirect_uri=uri)
    token=api('https://oauth.yandex.ru/token' if ya else 'https://oauth2.googleapis.com/token',post=post)
    cfg.update(access=token['access_token'],expires=time.time()+int(token.get('expires_in',3600)),refresh=token.get('refresh_token',cfg.get('refresh','')))
def auth(cfg):
    return ('OAuth ' if cfg['kind']==0 else 'Bearer ')+cfg['access']
def entries(cfg,stop,report):
    k=cfg['kind'];page='';offset=0;google={}
    while not stop():
        if k==0:
            res=api(YA+'/files',auth(cfg),dict(limit=100,offset=offset))
            for f in res['items']:
                yield f['path'],f['name'],f['modified'],f['size'],None
            offset+=len(res['items'])
            if len(res['items'])<100:break
            continue
        if k==2:
            url=GS+quote(cfg['bucket'],safe='')+'/o'
            res=api(url,auth(cfg),dict(maxResults=500,pageToken=page) if page else dict(maxResults=500))
            for f in res.get('items',[]):
                n=f['name']
                if not n.endswith('/'):yield n,n.split('/')[-1],f['updated'],int(f['size']),(url+'/'+quote(n,safe=''),{'alt':'media'})
        else:
            args=dict(q='trashed=false',pageSize=500,fields='nextPageToken,incompleteSearch,files(id,name,mimeType,parents,modifiedTime,size)',spaces='drive')
            if page:args['pageToken']=page
            res=api(GD,auth(cfg),args)
            if res.get('incompleteSearch'):raise ValueError('Облако вернуло неполный список.')
            for f in res.get('files',[]):google[f['id']]=f
            report(f'Google Диск   ·   найдено объектов {len(google)}')
        page=res.get('nextPageToken')
        if not page:break
    for uid,f in google.items():
        mime=f['mimeType']
        if mime=='application/vnd.google-apps.folder':continue
        parent=f;parts=[f['name']];visited=set()
        while parent.get('parents') and parent['parents'][0] in google:
            key=parent['parents'][0]
            if key in visited:break
            visited.add(key);parent=google[key];parts.insert(0,parent['name'])
        url=GD+'/'+quote(uid,safe='');name=f['name'];args={'alt':'media'}
        if mime in ['application/vnd.google-apps.'+s for s in ('document','spreadsheet','presentation','drawing')]:
            url+='/export';args={'mimeType':'application/pdf'};name+='.pdf'
        yield '/'.join(parts)+'  [ID '+uid+']',name,f['modifiedTime'],int(f.get('size',0)),(url,args)
def read(cfg,rel,source,e,stop):
    if source is None:
        link=api(YA+'/download',auth(cfg),{'path':rel})['href']
        res=request(link)
    else:res=request(source[0],auth(cfg),source[1])
    with res,tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/('source.'+e)
        with path.open('xb') as out:
            while not stop():
                block=res.read(262144)
                if not block:break
                if out.tell()+len(block)>150000000:raise ValueError('Размер')
                out.write(block)
        if stop():return '',None,''
        return core.extract(path,e,stop)
def sync(d,stop,report,silent=False):
    cfg=load(d)
    if cfg['kind']==3:
        return core.scan(d,cfg['folder'],stop,lambda n,e,p:report(f'Сеть   ·   {n} файлов   ·   '+p[-50:]))
    login(cfg,stop,report,silent);save(d,cfg)
    c=core.db();run=time.time_ns();count=errors=0
    try:
        for rel,name,modified,size,source in entries(cfg,stop,report):
            if stop():break
            if cfg['expires']<time.time()+90:
                login(cfg,stop,report,silent);save(d,cfg)
            count+=1;report(f'Облако   ·   {count}   ·   '+name[:60])
            dt=datetime.datetime.fromisoformat(modified.replace('Z','+00:00')).astimezone()
            stamp=int(dt.timestamp()*1000000)
            old=c.execute('select id,stamp,size,status,body from files where d=? and path=?',(d,rel)).fetchone()
            if old and old['stamp']==stamp and old['size']==size and not old['status'].startswith('Ошибка'):
                c.execute('update files set seen=? where id=?',(run,old['id']));c.commit();continue
            e=Path(name).suffix[1:].lower();kind=core.kindof(e)
            body='';pic=None;status='Только свойства'
            if size<=150000000 and e in core.PLAIN|core.OFFICE|core.IMAGES|{'pdf'}:
                try:body,pic,status=read(cfg,rel,source,e,stop)
                except Exception:
                    errors+=1;status='Ошибка чтения облака'
                    if old and old['body']:continue
            if stop():break
            with c:
                i=c.execute("""insert into files(d,path,name,dt,stamp,size,kind,topic,note,body,preview,status,seen)
                values(?,?,?,?,?,?,?,?,'',?,?,?,?) on conflict(d,path) do update set name=excluded.name,dt=excluded.dt,stamp=excluded.stamp,size=excluded.size,kind=excluded.kind,topic=excluded.topic,body=excluded.body,preview=excluded.preview,status=excluded.status,seen=excluded.seen returning id""",
                (d,rel,name,dt.strftime('%Y-%m-%d %H:%M:%S'),stamp,size,kind,core.classify(name+' '+body[:30000],kind),zlib.compress(body.encode()) if body else None,pic,status,run)).fetchone()[0]
                core.index(c,i,body)
        if not stop() and not errors:
            with c:
                c.execute('delete from idx where rowid in (select id from files where d=? and seen<>?)',(d,run))
                c.execute('delete from files where d=? and seen<>?',(d,run))
        return count,errors
    finally:c.close()



