"""Authenticated test fixture, never used by the app."""
import json, urllib.request, http.cookiejar
PASSWORD='fixture-test-password'
def configure(app):
    app.USERNAME='testadmin';app.PASSWORD=PASSWORD
def login(base):
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    urllib.request.install_opener(opener)
    request=urllib.request.Request(base+'/api/login',data=json.dumps({'username':'testadmin','password':PASSWORD}).encode(),headers={'Content-Type':'application/json'},method='POST')
    with opener.open(request,timeout=10) as response:assert response.status==200
