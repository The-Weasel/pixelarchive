"""Integration test: warning is atomic; only explicit confirmation creates duplicates."""
import concurrent.futures, json, sys, tempfile, threading, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app

def main():
 from auth_fixture import configure,login
 configure(app)
 with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
  app.DATA=Path(temp);app.DB=app.DATA/'pixelarchive.sqlite3';app.init()
  server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  base='http://127.0.0.1:'+str(server.server_port)
  login(base)
  def req(path,method='GET',data=None,expect=200):
   r=urllib.request.Request(base+path,method=method,data=json.dumps(data or {}).encode() if method!='GET' else None,headers={'Content-Type':'application/json'} if method!='GET' else {})
   try:response=urllib.request.urlopen(r,timeout=10)
   except urllib.error.HTTPError as e:response=e
   with response:
    body=json.loads(response.read());assert response.status in (expect if isinstance(expect,tuple) else (expect,)),(response.status,body)
    return response.status,body
  def post(d,expect=201):return req('/api/games','POST',d,expect)[1]
  def put(id,d,expect=200):return req('/api/games/'+str(id),'PUT',d,expect)[1]
  def rows():return req('/api/games')[1]
  def warn(d,ids):
   w=post(d,409);assert w['code']=='duplicate_game' and {m['id'] for m in w['matches']}==set(ids);return w
  try:
   # Manual matching ignores casing, whitespace and Unicode composed/decomposed form.
   original=post({'title':'Pokémon Red','platform':'Game Boy','region':'PAL','edition':'First','status':'owned'})
   candidate={'title':'  POKE\u0301MON   RED  ','platform':'game boy','region':'NTSC-U','edition':'Second','status':'wanted'}
   result=warn(candidate,[original['id']]);assert result['matches'][0]['region']=='PAL' and result['matches'][0]['edition']=='First' and result['matches'][0]['status']=='owned'
   assert len(rows())==1 # cancellation: no save, no mutation
   assert post({**candidate,'confirm_duplicate_ids':'yes'},400)['error']
   other=post({**candidate,'confirm_duplicate_ids':[original['id']]})
   assert len(rows())==2 and other['id']!=original['id']
   # Another copy has appeared since the warning: stale acknowledgement does not suppress it.
   warn({**candidate,'confirm_duplicate_ids':[original['id']]},[original['id'],other['id']])
   put(original['id'],{'notes':'existing duplicate, ordinary edit'})
   put(other['id'],{'status':'owned','region':'PAL'})
   assert len(rows())==2
   # Identical IGDB ID, even renamed title, matches same console.
   first=post({'title':'Same ID','platform':'SNES','igdb':{'id':567}})
   warn({'title':'Alternative title','platform':'SNES','igdb':{'id':567}},[first['id']])
   # Different hardware never warns.
   diff=post({'title':'Same ID','platform':'NES','igdb':{'id':567}})
   assert diff['id']!=first['id']
   # A newly introduced conflict when editing is warned and does not change the stored record.
   w=put(diff['id'],{'platform':'SNES'},409);assert w['code']=='duplicate_game' and w['matches'][0]['id']==first['id']
   assert req('/api/games/'+str(diff['id']))[1]['platform']=='NES'
   changed=put(diff['id'],{'platform':'SNES','confirm_duplicate_ids':[first['id']]});assert changed['platform']=='SNES'
   # Separately named console linked to the identical IGDB platform is recognized.
   req('/api/consoles','POST',{'name':'SNES alternate','igdb':{'id':19,'name':'Super Nintendo Entertainment System','label':'SNES'}},201)
   warn({'title':'Same ID','platform':'SNES alternate'},[first['id'],diff['id']])
   # Matching title is sufficient when records have no metadata, even if current one does.
   warn({'title':'Pokémon Red','platform':'Game Boy','igdb':{'id':800}},[original['id'],other['id']])
   # Concurrent requests: exactly one new entry, one warning.
   payload={'title':'Concurrent test','platform':'NES'}
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda _:req('/api/games','POST',payload,(201,409)),range(2)))
   assert sorted(s for s,_ in results)==[201,409]
   valid=next(g for s,g in results if s==201)
   warning=next(g for s,g in results if s==409)
   assert [m['id'] for m in warning['matches']]==[valid['id']]
   # Backup and restore preserve deliberately saved copies without prompts.
   backup=req('/api/backup')[1];n=len(rows())
   assert req('/api/restore','POST',backup)[1]['count']==n
   assert len(rows())==n
   print('Passed: duplicate title/IGDB checks, case/whitespace/Unicode normalization, platform isolation and aliases, warning cancellation, explicit override, stale acknowledgement, ordinary edits, edit conflict, concurrent requests, intentional duplicate backup/restore.')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
