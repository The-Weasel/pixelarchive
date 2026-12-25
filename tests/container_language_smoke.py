"""Language preference migration, restart behavior, public session and backups."""
import json,os,sys,tempfile,threading,urllib.request
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from v35_smoke import Client

def main():
 with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp,patch.dict(os.environ,{'APP_LANGUAGE':'auto'}):
  app.DATA=Path(temp);app.DB=app.DATA/'pixelarchive.sqlite3'
  app.USERNAME='testadmin';app.PASSWORD='fixture-test-password'
  app.init()
  def prefs():
   with app.db() as con:return app.settings_get(con)
  assert prefs()['language']=='de'
  with app.db() as con:
   app.settings_save(con,{**app.settings_get(con),'language':'de','theme':'light','region':'PAL','sidebar_width':320,'currency':'USD'})
  # Reproduce an upgrade from 3.6 without the instance metadata table.
  with app.db() as con:con.execute('DROP TABLE instance_config')
  os.environ['APP_LANGUAGE']='en';app.init()
  assert prefs()['language']=='en'
  assert prefs()['theme']=='light' and prefs()['region']=='PAL' and prefs()['sidebar_width']==320 and prefs()['currency']=='USD'
  assert prefs()=={**prefs(),'language':'en'}
  server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  anon=Client('http://127.0.0.1:'+str(server.server_port));admin=Client(anon.base)
  try:
   assert anon.req('/api/session')['language']=='en'
   admin.login('testadmin','fixture-test-password')
   assert admin.req('/api/settings')['language']=='en'
   assert admin.req('/api/backup')['settings']['language']=='en'
   # Normal app preference remains editable even with an explicit env value.
   admin.req('/api/settings','PUT',{'language':'de'})
   app.init();assert prefs()['language']=='de'
   assert anon.req('/api/session')['language']=='de'
   # Changing env means intentionally choose again.
   os.environ['APP_LANGUAGE']='auto';app.init();assert prefs()['language']=='de'
   os.environ['APP_LANGUAGE']='en';app.init();assert prefs()['language']=='en'
   # An explicit German selection also works, existing user and game retained.
   game=admin.req('/api/games','POST',{'title':'Fixture title','platform':'NES'},201)
   os.environ['APP_LANGUAGE']='de';app.init();assert prefs()['language']=='de'
   assert admin.req('/api/games')[0]['id']==game['id']
   assert admin.req('/api/settings')['theme']=='light'
   os.environ['APP_LANGUAGE']='invalid';app.init();assert prefs()['language']=='de'
   backup=admin.req('/api/backup')
   assert 'instance_config' not in backup
   logs=admin.req('/api/activity')['entries']
   assert any(e['actor']=='System' and e['action']=='settings_changed' and e['details']=={'fields':['language']} for e in logs)
   print('Passed: APP_LANGUAGE auto/de/en, legacy migration, session/login language, restart preserves UI choice, env change re-applies once, data and settings preserved, clean backup, activity log, invalid value.')
  finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':main()
