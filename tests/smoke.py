"""Run API smoke test against an isolated, empty test instance. No external cover calls."""
import base64, json, os, urllib.request, urllib.error
BASE=os.environ.get('TEST_URL','http://127.0.0.1:18080')
def request(path,method='GET',data=None,expect=200,raw=False):
    p=BASE+path
    req=urllib.request.Request(p,method=method,headers={'Content-Type':'application/json'} if method!='GET' else {},data=json.dumps(data or {}).encode() if method!='GET' else None)
    try: resp=urllib.request.urlopen(req,timeout=10)
    except urllib.error.HTTPError as e: resp=e
    assert resp.status==expect,(path,resp.status,resp.read())
    content=resp.read()
    return content if raw else json.loads(content)
from auth_fixture import login
login(BASE)
assert request('/health')['ok']
assert request('/api/games')==[]
assert 'PixelArchive' in request('/',raw=True).decode()
assert request('/api/games','POST',{'title':'','platform':'SNES'},400)['error']
assert request('/api/games','POST',{'title':'Test','platform':'SNES','cover':'javascript:alert(1)'},400)['error']
# 1x1 PNG (real upload content)
image=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0uUAAAAASUVORK5CYII=')
cover='data:image/png;base64,'+base64.b64encode(image).decode()
g=request('/api/games','POST',{'title':'Test & <Spiel>','platform':'SNES','price':'12,50','cover':cover,'status':'wanted','rating':5},201)
assert g['price']==12.5 and g['status']=='wanted' and g['cover'].startswith('/api/games/')
assert request(g['cover'],raw=True)==image
id=g['id']
g=request('/api/games/'+str(id),'PUT',{'status':'owned','region':'PAL','notes':'Persistentes Cover'})
assert g['status']=='owned' and g['region']=='PAL' and g['price']==12.5 and request(g['cover'],raw=True)==image
assert request('/api/covers/cache','POST',{'url':'https://example.com/n.png'},400)['error']
backup=request('/api/backup');assert backup['games'][0]['cover']==cover
assert request('/api/import.csv','POST',{'csv':'Titel;Konsole;Status;Preis\nMario;NES;besitz;3,50\nMario;NES;besitz;4,00\n'})=={'count':1,'skipped':1}
assert len(request('/api/games'))==2
csv=request('/api/export.csv',raw=True).decode('utf-8-sig');assert 'Mario;NES;owned' in csv
assert request('/api/restore','POST',{'format':'pixelarchiv','version':1,'games':[{'title':'broken'}]},400)['error']
assert len(request('/api/games'))==2
assert request('/api/restore','POST',backup)['count']==1
assert len(request('/api/games'))==1
restored=request('/api/games')[0];assert restored['notes']=='Persistentes Cover' and request(restored['cover'],raw=True)==image
assert request('/api/games/'+str(restored['id']),'DELETE')['ok']
assert request('/api/games')==[]
print('API smoke test passed: create, validation, local cover, edit, CSV dedup, backup/restore, delete.')
