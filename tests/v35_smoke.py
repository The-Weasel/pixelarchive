"""Authenticated 3.6.3 API tests: original 3.4 SQLite schema, all new persistence paths."""
import json, os, sys, tempfile, sqlite3, threading, urllib.request, urllib.error, http.cookiejar
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app, access

class Client:
 def __init__(self, base):
  self.base=base;self.cookies=http.cookiejar.CookieJar();self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))
 def req(self,path,method='GET',data=None,expect=200,raw=False,headers=None):
  r=urllib.request.Request(self.base+path,method=method,data=json.dumps(data or {}).encode() if method!='GET' else None,headers={'Content-Type':'application/json',**(headers or {})})
  try:response=self.opener.open(r,timeout=10)
  except urllib.error.HTTPError as e:response=e
  with response:
   body=response.read();assert response.status==expect,(path,response.status,body[:400])
  return body if raw else json.loads(body)
 def login(self,name,password,expect=200):return self.req('/api/login','POST',{'username':name,'password':password},expect)

def main():
 with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
  app.DATA=Path(temp);app.DB=app.DATA/'pixelarchive.sqlite3';app.USERNAME='rootadmin';app.PASSWORD='test-password-123'
  con=sqlite3.connect(app.DB)
  con.execute("""CREATE TABLE games(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, platform TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('owned','wanted','ordered','sold')),
    region TEXT NOT NULL DEFAULT '', condition TEXT NOT NULL DEFAULT '', completeness TEXT NOT NULL DEFAULT '',
    edition TEXT NOT NULL DEFAULT '', price INTEGER, date TEXT NOT NULL DEFAULT '', rating INTEGER, notes TEXT NOT NULL DEFAULT '',
    cover TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, igdb TEXT NOT NULL DEFAULT '{}', play_status TEXT NOT NULL DEFAULT 'unknown')""")
  con.execute("INSERT INTO games(id,title,platform,status,price,notes,created_at,updated_at,play_status) VALUES (42,'Legacy game','NES','owned',4250,'keep','old','old','completed')")
  con.execute("CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
  con.execute("INSERT INTO settings VALUES (1,?)",(json.dumps({'language':'de','theme':'dark','region':'PAL','sidebar_width':320,'card_size':230}),))
  con.commit();con.close()
  app.init()
  # Emulate an existing 3.5.1 database with no icon column, then migrate.
  with app.db() as con:con.execute('ALTER TABLE game_statuses DROP COLUMN icon')
  app.init();app.init()
  os.environ['PIXELARCHIVE_DATA_PATH']='/mnt/user/appdata/pixelarchive/test-storage'
  with app.db() as con:
   assert con.execute('SELECT password_hash FROM users').fetchone()[0].startswith('pbkdf2_sha256$600000$')
   assert 'CHECK(status' not in con.execute("SELECT sql FROM sqlite_master WHERE name='games'").fetchone()[0]
  server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base='http://127.0.0.1:'+str(server.server_port)
  anon,admin,member=Client(base),Client(base),Client(base)
  try:
   assert anon.req('/health')['version']=='3.6.3'
   assert b'Willkommen' in anon.req('/',raw=True) and b'/pixel/game-boy.png' in anon.req('/login',raw=True)
   assert anon.req('/api/games',expect=401)['error']
   assert anon.req('/api/backup',expect=401)['error']
   assert anon.req('/api/storage',expect=401)['error']
   assert anon.req('/api/session')['configured']
   anon.login('rootadmin','wrong password',401)
   admin.login('rootadmin',app.PASSWORD)
   cookie=list(admin.cookies)[0];assert cookie.name==access.COOKIE and 'HttpOnly' in cookie._rest and cookie._rest['SameSite']=='Strict'
   assert admin.req('/api/session')['user']['role']=='admin'
   assert admin.req('/api/storage')['source']=='/mnt/user/appdata/pixelarchive/test-storage'
   assert admin.req('/api/storage')['database']=='pixelarchive.sqlite3'
   assert all(x['icon']=='' for x in admin.req('/api/statuses'))
   assert admin.req('/api/statuses/owned','PUT',{'icon':'gamepad'})['ok']
   assert admin.req('/api/statuses/owned','PUT',{'icon':'<script>'},400)['error']
   assert admin.req('/api/statuses','POST',{'label':'Invalid icon','icon':[]},400)['error']
   assert b'PixelArchive' in admin.req('/',raw=True)
   assert admin.req('/api/games')[0]['id']==42 and admin.req('/api/games')[0]['notes']=='keep'
   assert admin.req('/api/games')[0]['price']==42.5 and admin.req('/api/games')[0]['play_status']=='completed'
   prefs=admin.req('/api/settings');assert prefs['sidebar_width']==320 and prefs['currency']=='EUR'
   prefs=admin.req('/api/settings','PUT',{'currency':'USD','show_owned':False,'show_spent':False});assert prefs['region']=='PAL' and prefs['currency']=='USD' and not prefs['show_owned'] and not prefs['show_spent']
   assert admin.req('/api/games')[0]['price']==42.5 # no currency conversion
   assert admin.req('/api/settings','PUT',{'currency':'GBP'},400)['error']
   assert admin.req('/api/settings','PUT',{'show_owned':'false'},400)['error']
   assert admin.req('/api/settings','PUT',{'theme':'light'},403,headers={'Origin':'https://malicious.test'})['error']
   # Authentication is not exposed by backup, and the original format stays valid.
   assert admin.req('/api/statuses/wanted','PUT',{'label':'Gesucht'})['ok']
   status=admin.req('/api/statuses','POST',{'label':'Verliehen','icon':'clean'},201)['id']
   custom=admin.req('/api/games','POST',{'title':'On loan','platform':'SNES','status':status,'completeness':'Modul + Anleitung'},201)
   assert custom['completeness']=='Modul + Anleitung'
   assert admin.req('/api/statuses/'+status,'PUT',{'icon':'tools'})['ok']
   assert next(x for x in admin.req('/api/statuses') if x['id']==status)['icon']=='tools'
   assert admin.req('/api/statuses/'+status,'PUT',{'label':'Other','icon':'star'},400)['error']
   assert next(x for x in admin.req('/api/statuses') if x['id']==status)['icon']=='tools'
   assert admin.req('/api/statuses/'+status,'PUT',{'label':'Other'},400)['error']
   assert admin.req('/api/statuses/'+status,'DELETE',expect=400)['error']
   assert admin.req('/api/games','POST',{'title':'Invalid','platform':'NES','status':'s_'+'f'*32},400)['error']
   wanted=admin.req('/api/games','POST',{'title':'Wanted','platform':'NES','status':'wanted'},201)
   assert admin.req('/api/statuses/wanted','PUT',{'label':'Not allowed'},400)['error']
   assert admin.req('/api/games/'+str(custom['id']),'PUT',{'status':'owned','completeness':'Custom Case (UGC)'})['status']=='owned'
   assert admin.req('/api/statuses/'+status,'PUT',{'label':'Verliehen 2'})['ok']
   assert admin.req('/api/statuses/'+status,'DELETE')['ok']
   sid=admin.req('/api/statuses','POST',{'label':'Reserviert','icon':'truck'},201)['id']
   reserv=admin.req('/api/games','POST',{'title':'Reserved','platform':'SNES','status':sid,'completeness':'Disc + Anleitung'},201)
   backup=admin.req('/api/backup');assert backup['format']=='pixelarchive' and 'statuses' in backup and 'users' not in backup and 'activity' not in backup and 'sessions' not in backup
   assert b'test-password-123' not in json.dumps(backup).encode()
   assert admin.req('/api/restore','POST',{**backup,'format':'pixelarchiv'})['count']==4
   assert admin.req('/api/restore','POST',backup)['count']==4
   assert next(x for x in backup['statuses'] if x['id']==sid)['icon']=='truck'
   assert next(x for x in admin.req('/api/statuses') if x['id']==sid)['icon']=='truck'
   legacy_backup={**backup,'statuses':[{k:v for k,v in x.items() if k!='icon'} for x in backup['statuses']]}
   assert admin.req('/api/restore','POST',legacy_backup)['count']==4
   assert all(x['icon']=='' for x in admin.req('/api/statuses'))
   assert admin.req('/api/restore','POST',backup)['count']==4
   assert any(g['status']==sid and g['completeness']=='Disc + Anleitung' for g in admin.req('/api/games'))
   # Cascade warning, exact confirmation, race protection and preservation of other console.
   snes=next(c for c in admin.req('/api/consoles') if c['name']=='SNES')
   path='/api/consoles/'+str(snes['id'])
   warn=admin.req(path,'DELETE',{},409);assert warn['code']=='console_has_games' and warn['count']==2
   extra=admin.req('/api/games','POST',{'title':'New SNES','platform':'SNES','completeness':'Nur Anleitung'},201)
   newer=admin.req(path,'DELETE',{'confirm_game_ids':warn['game_ids']},409);assert newer['count']==3
   assert len(admin.req('/api/games'))==5
   removed=admin.req(path,'DELETE',{'confirm_game_ids':newer['game_ids']});assert removed['deleted_games']==3
   assert all(g['platform']=='NES' for g in admin.req('/api/games'))
   assert not any(c['name']=='SNES' for c in admin.req('/api/consoles'))
   # Shared member: game changes allowed, global settings/admin operations denied.
   assert admin.req('/api/users','POST',{'username':'mismatch','password':'valid-password','password_confirmation':'different-password','role':'member'},400)['error']
   assert admin.req('/api/users','POST',{'username':'missing','password':'valid-password','role':'member'},400)['error']
   assert not any(u['username'] in ('mismatch','missing') for u in admin.req('/api/users'))
   admin.req('/api/users','POST',{'username':'friend','password':'friend-password-123','password_confirmation':'friend-password-123','role':'member'},201)
   friend_id=next(x['id'] for x in admin.req('/api/users') if x['username']=='friend')
   member.login('friend','friend-password-123')
   assert len(member.req('/api/games'))==2
   assert member.req('/api/settings','PUT',{'currency':'EUR'},403)['error']
   assert member.req('/api/users',expect=403)['error']
   assert member.req('/api/storage',expect=403)['error']
   assert member.req('/api/statuses/owned','PUT',{'icon':'star'},403)['error']
   assert member.req('/api/statuses','POST',{'label':'Blocked'},403)['error']
   assert member.req('/api/activity','DELETE',{'confirm':True},403)['error']
   member.req('/api/games','POST',{'title':'Member game','platform':'Game Boy'},201)
   assert len(admin.req('/api/games'))==3
   assert member.req('/api/account/password','PUT',{'current_password':'friend-password-123','password':'changed-password','password_confirmation':'not-the-same'},400)['error']
   assert member.req('/api/account/password','PUT',{'current_password':'friend-password-123','password':'changed-password'},400)['error']
   assert member.req('/api/session')['user']['username']=='friend'
   assert member.req('/api/account/password','PUT',{'current_password':'friend-password-123','password':'changed-password','password_confirmation':'changed-password'})['ok']
   member.req('/api/logout','POST')
   assert member.req('/api/games',expect=401)['error']
   member.login('friend','changed-password')
   assert admin.req('/api/users/'+str(friend_id),'PUT',{'password':'reset-password','password_confirmation':'incorrect-confirmation'},400)['error']
   assert member.req('/api/session')['user']['username']=='friend'
   admin.req('/api/users/'+str(friend_id),'PUT',{'password':'reset-password','password_confirmation':'reset-password'})
   assert member.req('/api/games',expect=401)['error']
   member.login('friend','reset-password')
   admin.req('/api/users/'+str(friend_id),'DELETE')
   assert member.req('/api/games',expect=401)['error']
   logs=admin.req('/api/activity')['entries']
   actions={x['action'] for x in logs}
   assert {'login','login_failed','logout','game_created','game_updated','game_status','console_deleted','status_renamed','status_icon_changed','status_created','status_deleted','settings_changed','backup_created','backup_restored','user_created','user_deleted','password_changed','password_reset'}<=actions
   assert any(x['action']=='console_deleted' and x['details']['count']==3 for x in logs)
   assert all(x['at'] and x['actor'] for x in logs)
   for password in (app.PASSWORD,'friend-password-123','changed-password','reset-password'):
    assert password not in json.dumps(logs)
   assert admin.req('/api/activity','DELETE',{},400)['error']
   admin.req('/api/activity','DELETE',{'confirm':True});assert [x['action'] for x in admin.req('/api/activity')['entries']]==['activity_cleared']
   # Startup idempotent and old password env cannot override changed password.
   admin.req('/api/account/password','PUT',{'current_password':app.PASSWORD,'password':'admin-new-password','password_confirmation':'admin-new-password'})
   app.init();admin.req('/api/logout','POST')
   anon.login('rootadmin',app.PASSWORD,401)
   admin.login('rootadmin','admin-new-password')
   assert admin.req('/api/settings')['currency']=='USD'
   assert len(admin.req('/api/games'))==3
   # Only owned is protected; the existing wanted record protects its status.
   for method in ('PUT','DELETE'):
    assert admin.req('/api/statuses/owned',method,{'label':'Forbidden'},400)['error']
    assert admin.req('/api/statuses/wanted',method,{'label':'Forbidden'},400)['error']
   held=next(g for g in admin.req('/api/games') if g['status']=='wanted')
   admin.req('/api/games/'+str(held['id']),'PUT',{'status':'owned'})
   for key,label in [('wanted','Gesucht neu'),('ordered','Abholung'),('sold','Abgegeben')]:
    assert admin.req('/api/statuses/'+key,'PUT',{'label':label})['ok']
   # Sold can be used, may not be changed/deleted while occupied, then can be deleted.
   soldgame=admin.req('/api/games','POST',{'title':'Sold test','platform':'Game Boy','status':'sold'},201)
   assert admin.req('/api/statuses/sold','PUT',{'label':'No'},400)['error']
   assert admin.req('/api/statuses/sold','DELETE',expect=400)['error']
   # Renamed sold is valid in a backup.
   renamed=admin.req('/api/backup')
   assert next(x for x in renamed['statuses'] if x['id']=='sold')['label']=='Abgegeben'
   admin.req('/api/restore','POST',renamed)
   soldgame=next(g for g in admin.req('/api/games') if g['title']=='Sold test')
   admin.req('/api/games/'+str(soldgame['id']),'DELETE')
   for key in ('wanted','ordered','sold'):
    assert admin.req('/api/statuses/'+key,'DELETE')['ok']
   ids=lambda: {x['id'] for x in admin.req('/api/statuses')}
   assert not ids().intersection({'wanted','ordered','sold'})
   app.init();assert not ids().intersection({'wanted','ordered','sold'})
   reduced=admin.req('/api/backup')
   admin.req('/api/restore','POST',reduced);assert not ids().intersection({'wanted','ordered','sold'})
   assert admin.req('/api/games','POST',{'title':'Invalid','platform':'NES','status':'wanted'},400)['error']
   # An old-format backup without statuses can restore a genuinely used deleted default.
   old={k:v for k,v in reduced.items() if k!='statuses'}
   old['games']=[{**old['games'][0],'status':'wanted'}]
   admin.req('/api/restore','POST',old)
   assert 'wanted' in ids() and 'ordered' not in ids() and 'sold' not in ids()
   assert admin.req('/api/games')[0]['status']=='wanted'
   print('Passed: legacy SQLite migration, auth/cookies/roles/CSRF, currency/no conversion, dynamic statuses and validation, status backup/restore, all four completeness values as stored text, cascade confirmation/race, persisted audit, account password/reset/delete/revocation, password confirmation, optional default status rename/delete, no reseed on restart, reduced and legacy backup restore.')
  finally:server.shutdown();server.server_close();t.join()

if __name__=='__main__':main()
