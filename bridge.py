"""Browser login using a private, per-account rclone configuration."""
import re,threading,subprocess,time,tempfile,os,json,secrets,datetime,base64
from pathlib import Path
EXE=Path(__file__).with_name('rclone.exe')
def run(path,password,args,stop,timeout=240,data=b'',report=None):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('RCLONE_')}
    if password:env['RCLONE_CONFIG_PASS']=password
    cmd=[str(EXE),'--config',str(path),'--ask-password=false','--retries','1','--low-level-retries','1']+args
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,creationflags=subprocess.CREATE_NO_WINDOW,cwd=path.parent) as proc:
        if report is not None:
            def monitor():
                for raw in proc.stderr:
                    match=re.search(rb'http://127\.0\.0\.1:53682/auth\?[a-zA-Z0-9_=&%.-]+',raw)
                    if match:report(match.group().decode())
            reader=threading.Thread(target=monitor,daemon=True);reader.start()
            proc.stdin.close()
            until=time.monotonic()+timeout
            while proc.poll() is None:
                if stop() or time.monotonic()>=until:
                    proc.kill();proc.wait();reader.join()
                    raise ValueError('Ожидание входа завершено. Чтобы повторить, нажмите «Обновить индекс».')
                time.sleep(.15)
            reader.join()
            if proc.returncode:raise ValueError('Вход не выполнен. Проверьте согласие в браузере или повторите через «Обновить индекс».')
            return b''
        end=time.monotonic()+timeout
        while True:
            if stop() or time.monotonic()>=end:
                proc.kill();proc.communicate()
                raise ValueError('Вход отменён или время ожидания истекло.')
            try:
                out,err=proc.communicate(input=data,timeout=.35);break
            except subprocess.TimeoutExpired:data=None
        if proc.returncode:
            if b'53682' in err and b'bind' in err:raise ValueError('Окно входа уже открыто. Закройте его и повторите попытку.')
            raise ValueError('Подключение не завершено. Проверьте согласие в браузере и интернет. Повторите через «Обновить индекс».')
        return out
def init(path,password,stop):
    run(path,None,['config','encryption','set'],stop,20,((password+'\n')*2).encode())
    if not encrypted(path):raise ValueError('Не удалось создать защищённое подключение.')
def encrypted(path):
    return path.exists() and b'RCLONE_ENCRYPT_V' in path.read_bytes()[:125]
def browser(cfg,stop,report):
    k=cfg['kind']
    if k not in (0,1):raise ValueError('Неизвестный провайдер')
    if cfg.get('access') and cfg['expires']>time.time()+30:return
    with tempfile.TemporaryDirectory(prefix='polka-') as tmp:
        path=Path(tmp)/'session.conf'
        password=cfg.get('passphrase') or secrets.token_urlsafe(42)
        if cfg.get('session'):
            path.write_bytes(base64.b64decode(cfg['session']))
            if not encrypted(path):raise ValueError('Повреждена запись подключения.')
            report('Обновляю доступ к диску…')
            try:run(path,password,['about','polka:','--json'],stop,50)
            except ValueError:
                raise ValueError('Нет связи или доступ отозван. Проверьте интернет. Для повторного входа добавьте сетевой диск ещё раз.') from None
        else:
            report('Войдите в аккаунт в браузере и подтвердите доступ для rclone. Ожидание до 4 минут…')
            init(path,password,stop)
            args=['--log-level=NOTICE','config','create','polka',('yandex','drive')[k],'config_is_local=true']
            if k:args+=['scope=drive.readonly','config_team_drive=false']
            run(path,password,args,stop,report=report)
        if not encrypted(path):raise ValueError('Ошибка защиты подключения.')
        try:
            setup=json.loads(run(path,password,['config','dump'],stop,15))['polka']
            token=json.loads(setup['token'])
            access=token['access_token']
            if not access:raise ValueError()
            stamp=token.get('expiry','')
            expires=datetime.datetime.fromisoformat(stamp.replace('Z','+00:00')).timestamp() if stamp and not stamp.startswith('0001') else time.time()+3000
        except (ValueError,TypeError,KeyError,OverflowError,OSError):
            raise ValueError('Не удалось подтвердить вход. Повторите подключение.') from None
        cfg.update(access=access,expires=expires,passphrase=password,session=base64.b64encode(path.read_bytes()).decode())
        report('Вход выполнен. Читаю список файлов…')

