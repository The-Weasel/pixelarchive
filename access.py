"""Local account, session and activity storage for PixelArchive."""
import hashlib, hmac, secrets, time, threading, json, sqlite3
from datetime import datetime, timezone
from http.cookies import SimpleCookie, CookieError

ITERATIONS=600_000
SESSION_SECONDS=12*60*60
COOKIE='pixelarchive_session'
_lock=threading.Lock()
_attempts={}
def timestamp():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def hash_password(password):
    salt=secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),bytes.fromhex(salt),ITERATIONS).hex()
    return f'pbkdf2_sha256${ITERATIONS}${salt}${digest}'
def verify_password(password,encoded):
    try:
        algorithm,n,salt,wanted=encoded.split('$')
        if algorithm!='pbkdf2_sha256' or not 100_000<=int(n)<=2_000_000:return False
        actual=hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),bytes.fromhex(salt),int(n)).hex()
        return hmac.compare_digest(actual,wanted)
    except (ValueError,TypeError,UnicodeError):return False
def valid_name(value):
    return isinstance(value,str) and 1<=len(value)<=64 and value==value.strip() and all(c.isprintable() for c in value)
def valid_password(value):
    if not isinstance(value,str) or not 10<=len(value)<=256:return False
    try:value.encode('utf-8');return True
    except UnicodeError:return False
def initialize(con,username,password):
    con.execute("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','member')), created_at TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at INTEGER NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, subject TEXT NOT NULL, details TEXT NOT NULL)""")
    con.execute('CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires_at)')
    con.execute('DELETE FROM sessions WHERE expires_at<=?',(int(time.time()),))
    if not con.execute('SELECT 1 FROM users LIMIT 1').fetchone() and password and valid_name(username) and len(password)<=256:
        # Legacy explicit APP_PASSWORD is migrated once, even if it is shorter than the new password policy.
        con.execute('INSERT INTO users(username,password_hash,role,created_at) VALUES (?,?,?,?)',(username,hash_password(password),'admin',timestamp()))
def token_hash(token):return hashlib.sha256(token.encode('ascii')).hexdigest()
def get_token(cookie):
    try:
        c=SimpleCookie();c.load(cookie or '')
        token=c[COOKIE].value if COOKIE in c else ''
        return token if len(token)==43 and token.isascii() and all(x.isalnum() or x in '-_' for x in token) else ''
    except (CookieError,ValueError):return ''
def session_user(con,token):
    if not token:return None
    r=con.execute('SELECT u.id,u.username,u.role FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>?',(token_hash(token),int(time.time()))).fetchone()
    return dict(r) if r else None
def create_session(con,user_id):
    con.execute('DELETE FROM sessions WHERE expires_at<=?',(int(time.time()),))
    token=secrets.token_urlsafe(32)
    con.execute('INSERT INTO sessions VALUES (?,?,?)',(token_hash(token),user_id,int(time.time())+SESSION_SECONDS))
    # Limit outstanding sessions per account.
    con.execute('DELETE FROM sessions WHERE user_id=? AND rowid NOT IN (SELECT rowid FROM sessions WHERE user_id=? ORDER BY rowid DESC LIMIT 20)',(user_id,user_id))
    return token
def clear_session(con,token):
    if token:con.execute('DELETE FROM sessions WHERE token_hash=?',(token_hash(token),))
def cookie_header(token,secure,clear=False):
    return f"{COOKIE}={'' if clear else token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={0 if clear else SESSION_SECONDS}"+('; Secure' if secure else '')
def allow_attempt(ip,username):
    now=time.monotonic()
    keys=[('ip',ip),('user',username.casefold()[:64])]
    with _lock:
        for k in list(_attempts):
            if now-_attempts[k][0]>300:del _attempts[k]
        if len(_attempts)>10000:return False
        if any(_attempts.get(k,(now,0))[1]>=10 for k in keys):return False
        for k in keys:
            start,count=_attempts.get(k,(now,0));_attempts[k]=(start,count+1)
        return True
def reset_attempt(ip,username):
    with _lock:
        _attempts.pop(('ip',ip),None);_attempts.pop(('user',username.casefold()[:64]),None)
def event(con,actor,action,subject='',details=None):
    con.execute('INSERT INTO activity(at,actor,action,subject,details) VALUES (?,?,?,?,?)',(timestamp(),str(actor)[:64],action,str(subject)[:240],json.dumps(details or {},ensure_ascii=False)))
    # Bounded audit history to avoid an unbounded homelab database.
    con.execute('DELETE FROM activity WHERE id <= (SELECT COALESCE(MAX(id),0)-10000 FROM activity)')

if __name__=='__main__':
    import sys, os, getpass
    from pathlib import Path
    if len(sys.argv)!=3 or sys.argv[1]!='reset':
        raise SystemExit('Usage: python access.py reset USERNAME')
    username=sys.argv[2]
    first=getpass.getpass('New password: ')
    second=getpass.getpass('Repeat new password: ')
    if first!=second or not valid_password(first):raise SystemExit('Passwords must match and contain 10–256 characters.')
    database=Path(os.environ.get('DATA_DIR',str(Path(__file__).parent/'data')))/'pixelarchive.sqlite3'
    if not database.is_file():raise SystemExit('Database not found.')
    with sqlite3.connect(database,timeout=15) as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('SELECT id,username FROM users WHERE username=? COLLATE NOCASE',(username,)).fetchone()
        if not row:raise SystemExit('Account not found.')
        con.execute('UPDATE users SET password_hash=? WHERE id=?',(hash_password(first),row[0]))
        con.execute('DELETE FROM sessions WHERE user_id=?',(row[0],))
        event(con,'System','password_reset',row[1])
    print('Password updated; previous sessions revoked.')
