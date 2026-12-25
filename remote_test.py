from unittest.mock import patch
import io,tempfile,core,cloud,brain,time
from pathlib import Path
with tempfile.TemporaryDirectory() as t:
    p=Path(t);core.HOME=p/'cache';c=core.db()
    when='2026-03-20T08:30:00Z'
    def fake(url,*args,**kwargs):
        if url==cloud.YA+'/files':return {'items':[dict(name='one.txt',path='disk:/one.txt',size=150,modified=when)]}
        if url==cloud.YA+'/download':return {'href':'https://example.invalid/one'}
        if url==cloud.GD:return {'files':[dict(id='parent',name='Folder',mimeType='application/vnd.google-apps.folder'),dict(id='U',name='two.txt',parents=['parent'],mimeType='text/plain',modifiedTime=when,size='75')]}
        if url==cloud.GS+'bucket/o':return {'items':[dict(name='Folder/three.txt',size='150',updated=when)]}
        raise AssertionError(url)
    def get(url,*args,**kwargs):
        return io.BytesIO('Московский университет. Диплом о высшем образовании.'.encode())
    (p/'folder').mkdir();(p/'folder'/'four.txt').write_text('Диплом о высшем образовании',encoding='utf8')
    for k in range(4):
        d='remote-'+str(k);cfg=dict(kind=k,bucket='bucket',access='fake',expires=time.time()+3600,folder=str(p/'folder'))
        cloud.save(d,cfg);assert cloud.load(d)==cfg
        c.execute('insert into drives values(?,?)',(d,'test'));c.commit()
        with patch.object(cloud,'api',fake),patch.object(cloud,'request',get):
            assert cloud.sync(d,lambda:False,print)==(1,0)
            assert cloud.sync(d,lambda:False,print)==(1,0)
    assert len(core.query(c,'диплом'))==4
    brain.build(lambda:False,print)
    assert len(brain.rank(c,'где я учился','','','','','',201,0))==4
    c.close()
print('OK')

