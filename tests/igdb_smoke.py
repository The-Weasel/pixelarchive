"""Offline integration test for IGDB auth, API shapes, covers, and v1 DB migration."""
import base64, io, json, sqlite3, sys, tempfile, threading, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app, igdb

FAKE_GAME={
 'id':12345,'name':'Fixture Adventure','cover':{'image_id':'co_test'},
 'platforms':[{'id':19,'name':'Super Nintendo Entertainment System','abbreviation':'SNES'},{'id':4,'name':'Nintendo 64'}],
 'first_release_date':662688000, 'release_dates':[{'platform':19,'date':662688000},{'platform':4,'date':852076800}],
 'genres':[{'name':'Adventure'}],'themes':[{'name':'Fantasy'}],'game_modes':[{'name':'Single player'}],
 'involved_companies':[{'company':{'name':'Fixture Studio'},'developer':True,'publisher':False},{'company':{'name':'Fixture Publisher'},'publisher':True}],
 'summary':'A test story.', 'total_rating':88.5,'total_rating_count':42,'franchises':[{'name':'Fixture Series'}],
 'url':'https://www.igdb.com/games/fixture-adventure'
}
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0uUAAAAASUVORK5CYII=')
class FakeUpstream:
 def __init__(self):self.tokens=0;self.queries=[];self.images=0
 def open(self,req,timeout=12):
  if req.full_url==igdb.TOKEN_URL:
   assert req.get_method()=='POST' and parse_qs(req.data.decode())['grant_type']==['client_credentials']
   assert parse_qs(req.data.decode())['client_secret']==['testsecret'];self.tokens+=1
   return io.BytesIO(json.dumps({'access_token':'token_'+str(self.tokens),'expires_in':10000}).encode())
  if req.full_url==igdb.API_URL:
   assert req.get_header('Client-id')=='testclient' and req.get_header('Authorization')==f'Bearer token_{self.tokens}'
   self.queries.append(req.data.decode())
   if len(self.queries)==1: raise urllib.error.HTTPError(req.full_url,401,'expired',{},None)
   return io.BytesIO(json.dumps([FAKE_GAME]).encode())
  if igdb.is_image_url(req.full_url):self.images+=1;return io.BytesIO(PNG)
  raise AssertionError('Unexpected URL: '+req.full_url)

def main():
 from auth_fixture import configure,login
 configure(app)
 with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
  app.DATA=Path(temp);app.DB=app.DATA/'pixelarchive.sqlite3'
  # Real old-schema row with no IGDB column. Verify migration never resets data.
  con=sqlite3.connect(app.DB)
  con.execute('''CREATE TABLE games (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, platform TEXT NOT NULL,
    status TEXT NOT NULL, region TEXT NOT NULL DEFAULT '', condition TEXT NOT NULL DEFAULT '', completeness TEXT NOT NULL DEFAULT '',
    edition TEXT NOT NULL DEFAULT '', price INTEGER, date TEXT NOT NULL DEFAULT '', rating INTEGER, notes TEXT NOT NULL DEFAULT '',
    cover TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
  con.execute("INSERT INTO games (title,platform,status,price,notes,created_at,updated_at) VALUES ('Old game','NES','owned',799,'keep me','old','old')")
  con.commit();con.close();app.init();app.init()
  igdb.CLIENT_ID='';igdb.CLIENT_SECRET=''
  fake=FakeUpstream();igdb.OPENER=fake;app.OPENER=fake
  server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  base='http://127.0.0.1:'+str(server.server_port)
  login(base)
  def req(path,method='GET',data=None,expect=200,raw=False):
   r=urllib.request.Request(base+path,method=method,data=json.dumps(data or {}).encode() if method!='GET' else None,headers={'Content-Type':'application/json'} if method!='GET' else {})
   try: response=urllib.request.urlopen(r,timeout=5)
   except urllib.error.HTTPError as e:response=e
   with response:
    body=response.read();assert response.status==expect,(path,response.status,body)
   assert b'testsecret' not in body and b'token_2' not in body
   return body if raw else json.loads(body)
  try:
   old=req('/api/games')[0];assert old['title']=='Old game' and old['price']==7.99 and old['notes']=='keep me' and old['igdb']=={}
   assert req('/api/igdb/status')=={'configured':False}
   assert req('/api/igdb/search','POST',{'q':'Fixture'},503)['error']
   igdb.CLIENT_ID='testclient';igdb.CLIENT_SECRET='testsecret'
   assert req('/api/igdb/status')=={'configured':True}
   response=req('/api/igdb/search','POST',{'q':'Fixture','platform':'SNES'})
   game=response['results'][0];assert game['id']==12345 and response['platform_filtered'] and game['platforms'][0]['label']=='SNES'
   assert game['developers']==['Fixture Studio'] and game['publishers']==['Fixture Publisher'] and game['rating']==88.5
   assert game['platform_dates']['4'] and game['cover'].endswith('/co_test.jpg')
   assert fake.tokens==2 and len(fake.queries)==2 and 'where platforms = (19);' in fake.queries[0]
   req('/api/igdb/search','POST',{'q':'Fixture','platform':'SNES'});assert len(fake.queries)==2 # cache
   req('/api/igdb/search','POST',{'q':'evil";fields *;','platform':'SNES'});assert 'search "evil fields *";' in fake.queries[-1]
   cover=req('/api/covers/cache','POST',{'url':game['cover']})['cover'];assert fake.images==1 and cover.startswith('data:image/png;base64,')
   assert req('/api/covers/cache','POST',{'url':game['cover']+'?evil=1'},400)['error']
   saved=req('/api/games','POST',{'title':game['title'],'platform':'SNES','status':'wanted','cover':cover,'igdb':game},201)
   assert saved['igdb']['id']==12345 and saved['igdb']['summary']=='A test story.'
   assert req(saved['cover'],raw=True)==PNG
   edited=req('/api/games/'+str(saved['id']),'PUT',{'status':'owned','region':'PAL','notes':'my note','price':'50'})
   assert edited['igdb']['id']==12345 and edited['notes']=='my note' and edited['price']==50
   old_updated=req('/api/games/'+str(old['id']),'PUT',{'igdb':game});assert old_updated['notes']=='keep me' and old_updated['price']==7.99
   backup=req('/api/backup');assert len(backup['games'])==2 and backup['games'][1]['cover']==cover
   assert req('/api/restore','POST',backup)['count']==2
   actual=req('/api/games');assert all(g['igdb']['id']==12345 for g in actual)
   assert 'igdb;' not in req('/api/export.csv',raw=True).decode('utf-8-sig').splitlines()[0]
   assert req('/api/games','POST',{'title':'broken','platform':'NES','igdb':{'id':-1}},400)['error']
   print('Passed: legacy DB migration, missing credentials, OAuth retry/cache, safe search query, platform mapping, metadata and local cover, preservation on edit, backup/restore.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
