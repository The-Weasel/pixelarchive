"""Offline v3 integration tests: settings, consoles, platform search, progress, backup."""
import base64, io, json, sqlite3, sys, tempfile, threading, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app, igdb
ROW={'id':19,'name':'Super Nintendo Entertainment System','abbreviation':'SNES','platform_logo':{'image_id':'logo_snes'},'generation':4,'platform_family':{'name':'Nintendo'},'platform_type':{'name':'Console'},'summary':'Test hardware description','url':'https://www.igdb.com/platforms/snes','versions':[{'main_manufacturer':{'company':{'name':'Nintendo'}},'platform_version_release_dates':[{'date':662688000}]}]}
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0uUAAAAASUVORK5CYII=')
class FakeUpstream:
 def __init__(self):self.platform_queries=[]
 def open(self,req,timeout=12):
  if req.full_url==igdb.TOKEN_URL:return io.BytesIO(b'{"access_token":"fake-token","expires_in":10000}')
  if req.full_url==igdb.PLATFORM_URL:
   assert req.get_header('Authorization')=='Bearer fake-token';self.platform_queries.append(req.data.decode());return io.BytesIO(json.dumps([ROW]).encode())
  if igdb.is_logo_url(req.full_url):return io.BytesIO(PNG)
  raise AssertionError('Unexpected URL: '+req.full_url)

def main():
 from auth_fixture import configure,login
 configure(app)
 with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
  app.DATA=Path(temp);app.DB=app.DATA/'pixelarchive.sqlite3'
  con=sqlite3.connect(app.DB)
  con.execute('''CREATE TABLE games (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, platform TEXT NOT NULL,
   status TEXT NOT NULL, region TEXT NOT NULL DEFAULT '', condition TEXT NOT NULL DEFAULT '', completeness TEXT NOT NULL DEFAULT '',
   edition TEXT NOT NULL DEFAULT '', price INTEGER, date TEXT NOT NULL DEFAULT '', rating INTEGER, notes TEXT NOT NULL DEFAULT '',
   cover TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, igdb TEXT NOT NULL DEFAULT '{}')''')
  con.execute("INSERT INTO games (title,platform,status,price,notes,created_at,updated_at) VALUES ('Old game','SNES','owned',799,'keep me','old','old')")
  # Existing v3 database: the original consoles table has no photo column.
  con.execute("CREATE TABLE consoles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE, igdb TEXT NOT NULL DEFAULT '{}', logo TEXT NOT NULL DEFAULT '')")
  con.execute("INSERT INTO consoles (name) VALUES ('SNES')")
  con.execute("CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
  con.execute('INSERT INTO settings VALUES (1,?)',(json.dumps({'language':'de','theme':'dark','region':''}),))
  con.commit();con.close();app.init();app.init()
  igdb.CLIENT_ID='testclient';igdb.CLIENT_SECRET='testsecret';igdb.TOKEN='';fake=FakeUpstream();igdb.OPENER=fake;app.OPENER=fake
  server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(server.server_port)
  login(base)
  def req(path,method='GET',data=None,expect=200,raw=False):
   r=urllib.request.Request(base+path,method=method,data=json.dumps(data or {}).encode() if method!='GET' else None,headers={'Content-Type':'application/json'} if method!='GET' else {})
   try:response=urllib.request.urlopen(r,timeout=5)
   except urllib.error.HTTPError as e:response=e
   with response:body=response.read();assert response.status==expect,(path,response.status,body)
   return body if raw else json.loads(body)
  try:
   assert req('/health')=={'ok':True,'version':'3.6.2'} and b'EN =' in req('/i18n.js?v=3.6.2',raw=True)
   html=req('/',raw=True);assert b'v3.6.2' in html and b'/hardware.js?v=3.6.2' in html
   assert b'Wikimedia' not in req('/hardware.js?v=3.6.2',raw=True)
   pixel_dir=Path(__file__).resolve().parents[1]/'static'/'pixel'
   assert len(list(pixel_dir.glob('*.png')))==38
   for sprite in pixel_dir.glob('*.png'):
    assert req('/pixel/'+sprite.name,raw=True)==sprite.read_bytes()
   assert req('/pixel/not-present.png',expect=404)['error']
   assert req('/pixel/../app.py',expect=404)['error']

   g=req('/api/games')[0];assert g['notes']=='keep me' and g['play_status']=='unknown' and g['price']==7.99
   prefs=req('/api/settings');assert prefs=={'language':'de','theme':'dark','region':'','sidebar_width':240,'card_size':190,'currency':'EUR','show_owned':True,'show_spent':True}
   prefs=req('/api/settings','PUT',{'language':'en','theme':'light','region':'PAL'});assert prefs['language']=='en' and req('/api/settings')==prefs
   assert req('/api/settings','PUT',{'language':'xx'},400)['error']
   prefs=req('/api/settings','PUT',{'sidebar_width':355});assert prefs=={'language':'en','theme':'light','region':'PAL','sidebar_width':355,'card_size':190,'currency':'EUR','show_owned':True,'show_spent':True}
   prefs=req('/api/settings','PUT',{'card_size':260});assert prefs['card_size']==260 and prefs['sidebar_width']==355
   for invalid in ({'sidebar_width':179},{'sidebar_width':461},{'sidebar_width':True},{'card_size':129},{'card_size':331},{'card_size':170.5},{'card_size':'220'}):
    assert req('/api/settings','PUT',invalid,400)['error']
   assert req('/api/settings')==prefs

   consoles=req('/api/consoles');assert consoles[0]['name']=='SNES' and consoles[0]['igdb']=={}
   r=req('/api/consoles/sync','POST');assert r['count']==1
   console=req('/api/consoles')[0];assert console['igdb']['manufacturers']==['Nintendo'] and console['logo'].endswith('/logo_snes.png')
   result=req('/api/igdb/platforms','POST',{'q':'Super Nintendo'})['results'][0];assert result['label']=='SNES' and result['generation']==4
   assert any('search "Super Nintendo"' in q for q in fake.platform_queries)
   logo=req('/api/covers/cache','POST',{'url':result['logo']})['cover'];assert logo.startswith('data:image/png;base64,')
   console=req('/api/consoles','POST',{'name':'SNES','igdb':result,'logo':logo},201);assert req(console['logo'],raw=True)==PNG
   unchanged=req('/api/consoles','POST',{'name':'SNES','igdb':result},201);assert req(unchanged['logo'],raw=True)==PNG
   assert unchanged['photo']==''
   assert unchanged['display_name']==''
   alias=req('/api/consoles','POST',{'name':'SNES','display_name':'Super NES PAL'},201)
   assert alias['name']=='SNES' and alias['display_name']=='Super NES PAL' and alias['igdb']['id']==19
   assert req('/api/games')[0]['platform']=='SNES' and req(alias['logo'],raw=True)==PNG
   assert req('/api/consoles','POST',{'name':'SNES','display_name':'x'*101},400)['error']
   assert req('/api/consoles','POST',{'name':'SNES','display_name':False},400)['error']
   cleared=req('/api/consoles','POST',{'name':'SNES','display_name':''},201);assert cleared['display_name']=='' and cleared['igdb']['id']==19
   req('/api/consoles','POST',{'name':'SNES','display_name':'  Super NES PAL  '},201)

   assert b'HARDWARE_PHOTOS' in req('/hardware.js',raw=True)
   with_photo=req('/api/consoles','POST',{'name':'SNES','photo':logo},201)
   assert req(with_photo['photo'],raw=True)==PNG and req(with_photo['logo'],raw=True)==PNG
   assert with_photo['igdb']['id']==19
   preserved=req('/api/consoles','POST',{'name':'SNES','igdb':result},201)
   assert req(preserved['photo'],raw=True)==PNG and preserved['display_name']=='Super NES PAL'
   assert req('/api/consoles','POST',{'name':'SNES','photo':'https://example.com/image.jpg'},400)['error']
   removed=req('/api/consoles','POST',{'name':'SNES','photo':''},201)
   assert removed['photo']=='' and req(with_photo['photo'],expect=404)['error']
   req('/api/consoles','POST',{'name':'SNES','photo':logo},201)

   manual=req('/api/consoles','POST',{'name':'Custom console'},201);assert manual['name']=='Custom console'
   assert req('/api/consoles/'+str(manual['id']),'DELETE')['ok'];assert req('/api/consoles/'+str(console['id']),'DELETE',expect=409)['error']
   edited=req('/api/games/'+str(g['id']),'PUT',{'play_status':'completed'});assert edited['play_status']=='completed' and edited['notes']=='keep me'
   assert req('/api/games/'+str(g['id']),'PUT',{'play_status':'wrong'},400)['error']
   backup=req('/api/backup');assert backup['settings']==prefs and backup['consoles'][0]['logo']==logo and backup['consoles'][0]['photo']==logo and backup['consoles'][0]['display_name']=='Super NES PAL' and backup['games'][0]['play_status']=='completed' and backup['games'][0]['platform']=='SNES'
   req('/api/settings','PUT',{'language':'de','theme':'dark','region':''});assert req('/api/restore','POST',backup)['count']==1
   assert req('/api/settings')==prefs and req('/api/games')[0]['play_status']=='completed' and req('/api/consoles')[0]['display_name']=='Super NES PAL'
   assert req(req('/api/consoles')[0]['logo'],raw=True)==PNG
   assert req(req('/api/consoles')[0]['photo'],raw=True)==PNG
   # Real reopen of database (the same persisted file)
   app.init();assert req('/api/settings')==prefs and req('/api/games')[0]['notes']=='keep me'
   print('Passed: legacy migration, separate console display names, canonical game/IGDB identity, partial validated layout settings, PNG serving, photo storage, play status, backup/restore.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
