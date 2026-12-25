from unittest.mock import patch
from pathlib import Path
import tempfile,io,hashlib,sqlite3
import updates,core

def run():
    data=b'public release'
    asset=dict(state='uploaded',name='Polka.exe',browser_download_url='https://github.com/test/polka/releases/download/v4.2.0/Polka.exe',digest='sha256:'+hashlib.sha256(data).hexdigest(),size=len(data))
    release=dict(tag_name='v4.2.0',prerelease=False,draft=False,assets=[asset],body='Test')
    with patch.object(updates,'REPOSITORY','test/polka'),patch.object(updates,'REPO_ID',10),patch.object(updates,'VERSION','4.1.0'),patch.object(updates,'api',lambda path:release if path else dict(id=10,full_name='test/polka')):
        ready=updates.latest();assert ready['tag']=='v4.2.0'
        with patch.object(updates,'REPO_ID',999):
            try:updates.latest();assert False
            except ValueError:pass
        for tag in ('v3.8.0','v4.1.0'):
            release['tag_name']=tag;assert updates.latest() is None
        release.update(tag_name='v4.2.0',prerelease=True);assert updates.latest() is None
        release.update(prerelease=False);asset['digest']=None
        try:updates.latest();assert False
        except ValueError:pass
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        with patch.object(updates,'get',lambda u:io.BytesIO(data)):
            updates.download(ready,folder/'ok',lambda:False,lambda n:None)
            assert (folder/'ok').read_bytes()==data
            try:updates.download(ready,folder/'cancel',lambda:True,lambda n:None);assert False
            except InterruptedError:pass
        with patch.object(updates,'get',lambda u:io.BytesIO(data[::-1])):
            try:updates.download(ready,folder/'tampered',lambda:False,lambda n:None);assert False
            except ValueError:pass
        with patch.object(core,'HOME',folder):
            c=core.db();c.execute("insert into drives values('d','demo')")
            c.execute("insert into versions(project,kind,title,action,payload) values('A','text','test','edit',x'1234')");c.commit()
            (folder/'style.ini').write_bytes(b'interval=17')
            (folder/'pages').mkdir();(folder/'pages'/'sample.pdf').write_bytes(b'sample')
            (folder/'remote-fixture.dat').write_bytes(b'fixture')
            updates.backup(folder,folder/'backup')
            db=sqlite3.connect(folder/'backup'/'catalog.sqlite')
            assert db.execute('select count(*) from versions').fetchone()[0]==1
            assert db.execute('select name from drives').fetchone()[0]=='demo'
            assert (folder/'backup'/'style.ini').read_bytes()==b'interval=17'
            assert (folder/'pages'/'sample.pdf').read_bytes()==b'sample'
            assert (folder/'remote-fixture.dat').read_bytes()==b'fixture'
            db.close();c.close()
    print('OK — release pinning, version order, integrity, cancellation, SQLite WAL, settings and history')
if __name__=='__main__':run()
