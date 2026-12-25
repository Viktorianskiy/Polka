from unittest.mock import patch
import threading,cloud
from urllib.request import urlopen
from urllib.parse import parse_qs,urlsplit,urlencode
for k in range(3):
    cfg=dict(kind=k,client='test',secret='test' if k else '')
    def fake_open(url):
        q=parse_qs(urlsplit(url).query)
        assert q['scope']==[cloud.SCOPES[k]] and q['code_challenge_method']==['S256']
        threading.Thread(target=lambda:urlopen(q['redirect_uri'][0]+'?'+urlencode({'code':'fake','state':q['state'][0]}),timeout=5).close()).start()
        return True
    def token(url,post):
        assert post['code']=='fake' and post['code_verifier']
        return dict(access_token='test',refresh_token='test')
    with patch.object(cloud.webbrowser,'open',fake_open),patch.object(cloud,'api',token):
        cloud.login(cfg,lambda:False,print)
        assert cfg['access']=='test'
print('OK')

