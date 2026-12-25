import app,quick,core,cloud,tempfile,bridge,json,time,io
from pathlib import Path
from unittest.mock import patch
qt=app.QApplication([]);qt.setStyle('Fusion')
qt.setWindowIcon(app.QIcon('polka.ico'))
original=bridge.run
def simulate(path,password,args,stop,*extra,**kw):
    if 'create' in args:
        if 'drive' in args:assert 'scope=drive.readonly' in args
        kw['report']('http://127.0.0.1:53682/auth?state=test')
        return original(path,password,['config','create','polka','local'],stop)
    if 'dump' in args:return json.dumps({'polka':{'token':json.dumps({'access_token':'fixture','expiry':'2035-09-10T10:00:00Z'})}})
    return original(path,password,args,stop,*extra,**kw)
def fixture(cfg,stop,report):
    assert cfg['access']=='fixture'
    yield 'example.txt','example.txt','2024-01-01T10:00:00Z',300,('https://example.invalid/',{})
with tempfile.TemporaryDirectory() as t:
    core.HOME=Path(t)/'db'
    w=app.Window()
    w.setAttribute(app.Qt.WA_DontShowOnScreen)
    for k in (0,1):
        with patch.object(bridge,'run',simulate),patch.object(cloud,'entries',fixture),patch.object(cloud,'request',lambda *a,**kw:io.BytesIO('Договор аренды автомобиля'.encode())):
            def click():
                modal=qt.activeModalWidget();modal.provider.setCurrentIndex(k);modal.submit.click()
            app.QTimer.singleShot(100,click);w.connect_cloud()
            while w.worker:qt.processEvents()
            assert len(w.rows)==1 and w.rows[0]['drive']==cloud.PROVIDERS[k],w.status.text()
            assert cloud.load(w.selected)['access']=='fixture'
    with patch.object(cloud,'request',side_effect=AssertionError):
        w.list.setCurrentRow(0);w.search.setText('брал машину напрокат');w.refresh()
        assert len(w.rows)==2
    w.close()
print('OK')

