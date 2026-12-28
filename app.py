#!/usr/bin/env python3
"""PixelArchive: portable, single-user collection manager, stdlib-only."""
import base64, csv, hmac, io, json, os, re, sqlite3, threading, time, unicodedata
import igdb, access, ssl, secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('DATA_DIR', str(ROOT/'data')))
DB = DATA/'pixelarchive.sqlite3'
PORT = int(os.environ.get('PORT','8080'))
PASSWORD = os.environ.get('APP_PASSWORD','')
USERNAME = os.environ.get('APP_USER','admin')
PLATFORMS = json.loads((ROOT/'platforms.json').read_text())
PLATFORM_MAP = {row[0]:row[1] for row in PLATFORMS if row[1]}
STATUSES = {'owned','wanted','ordered','sold'}
STATUS_LABEL = {'owned':'In Sammlung','wanted':'Wunschliste','ordered':'Bestellt','sold':'Verkauft'}
CSV_FIELDS = ['title','platform','status','region','condition','completeness','edition','price','date','rating','notes','cover','play_status']
PLAY_STATES={'unknown','unplayed','playing','played','completed'}
REGIONS={'','PAL','NTSC-U','NTSC-J','Region Free','Unbekannt'}
DEFAULT_SETTINGS={'language':'de','theme':'dark','region':'','sidebar_width':240,'card_size':190,'currency':'EUR','show_owned':True,'show_spent':True}
VERSION='3.6.3'
FIELDS = CSV_FIELDS + ['igdb']
MAX_BODY = 100 * 1024 * 1024
MAX_IMAGE = 4 * 1024 * 1024
MAX_RECORDS = 15000
COVER_HOST = 'https://thumbnails.libretro.com/'
COVER_CACHE = {}
COVER_LOCK = threading.Lock()

class BadRequest(Exception): pass
class NotFound(Exception): pass
class Forbidden(Exception): pass

def now(): return datetime.now(timezone.utc).isoformat(timespec='microseconds')

@contextmanager
def db():
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        with con: yield con
    finally: con.close()

def init():
    DATA.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('''CREATE TABLE IF NOT EXISTS games (
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, platform TEXT NOT NULL,
          status TEXT NOT NULL,
          region TEXT NOT NULL DEFAULT '', condition TEXT NOT NULL DEFAULT '', completeness TEXT NOT NULL DEFAULT '',
          edition TEXT NOT NULL DEFAULT '', price INTEGER, date TEXT NOT NULL DEFAULT '', rating INTEGER,
          notes TEXT NOT NULL DEFAULT '', cover TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )''')
        # Non-destructive schema upgrade for existing 1.x installations.
        if 'igdb' not in {row['name'] for row in con.execute('PRAGMA table_info(games)')}:
            con.execute("ALTER TABLE games ADD COLUMN igdb TEXT NOT NULL DEFAULT '{}'")
        if 'play_status' not in {row['name'] for row in con.execute('PRAGMA table_info(games)')}:
            con.execute("ALTER TABLE games ADD COLUMN play_status TEXT NOT NULL DEFAULT 'unknown'")
        # Upgrade legacy status constraint atomically, preserving IDs and all records.
        schema=con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='games'").fetchone()[0]
        if re.search(r"CHECK\s*\(\s*status\s+IN",schema,re.I):
            if not con.in_transaction:con.execute('BEGIN IMMEDIATE')
            cols=','.join(['id']+FIELDS+['created_at','updated_at'])
            seq=con.execute("SELECT seq FROM sqlite_sequence WHERE name='games'").fetchone()
            con.execute("""CREATE TABLE games_v35(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, platform TEXT NOT NULL,
                status TEXT NOT NULL, region TEXT NOT NULL DEFAULT '', condition TEXT NOT NULL DEFAULT '', completeness TEXT NOT NULL DEFAULT '',
                edition TEXT NOT NULL DEFAULT '', price INTEGER, date TEXT NOT NULL DEFAULT '', rating INTEGER, notes TEXT NOT NULL DEFAULT '',
                cover TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, igdb TEXT NOT NULL DEFAULT '{}', play_status TEXT NOT NULL DEFAULT 'unknown')""")
            con.execute(f'INSERT INTO games_v35 ({cols}) SELECT {cols} FROM games')
            con.execute('DROP TABLE games')
            con.execute('ALTER TABLE games_v35 RENAME TO games')
            if seq:con.execute("UPDATE sqlite_sequence SET seq=MAX(seq,?) WHERE name='games'",(seq[0],))
        con.execute('CREATE INDEX IF NOT EXISTS by_platform ON games(platform, status)')
        con.execute('CREATE INDEX IF NOT EXISTS by_status ON games(status)')
        # Standard statuses are seeded only once. Deletion in an existing catalogue persists.
        if not con.in_transaction:con.execute('BEGIN IMMEDIATE')
        fresh_status_catalog=not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='game_statuses'").fetchone()
        con.execute("CREATE TABLE IF NOT EXISTS game_statuses(id TEXT PRIMARY KEY, label TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL, icon TEXT NOT NULL DEFAULT '')")
        if 'icon' not in {row['name'] for row in con.execute('PRAGMA table_info(game_statuses)')}:
            con.execute("ALTER TABLE game_statuses ADD COLUMN icon TEXT NOT NULL DEFAULT ''")
        if fresh_status_catalog:
            for position, key in enumerate(('owned','wanted','ordered','sold')):
                con.execute('INSERT INTO game_statuses (id,label,position) VALUES (?,?,?)',(key,'',position))
        else:
            con.execute("INSERT OR IGNORE INTO game_statuses (id,label,position) VALUES ('owned','',0)")
        access.initialize(con,USERNAME,PASSWORD)

        con.execute("CREATE TABLE IF NOT EXISTS consoles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE, igdb TEXT NOT NULL DEFAULT '{}', logo TEXT NOT NULL DEFAULT '', photo TEXT NOT NULL DEFAULT '', display_name TEXT NOT NULL DEFAULT '')")
        if 'photo' not in {row['name'] for row in con.execute('PRAGMA table_info(consoles)')}:
            con.execute("ALTER TABLE consoles ADD COLUMN photo TEXT NOT NULL DEFAULT ''")
        if 'display_name' not in {row['name'] for row in con.execute('PRAGMA table_info(consoles)')}:
            con.execute("ALTER TABLE consoles ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
        con.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
        con.execute('INSERT OR IGNORE INTO settings VALUES (1,?)',(json.dumps(DEFAULT_SETTINGS),))
        apply_container_language(con)
        con.execute('INSERT OR IGNORE INTO consoles (name) SELECT DISTINCT platform FROM games')

def image_type(raw):
    if raw.startswith(b'\x89PNG\r\n\x1a\n'): return 'image/png'
    if raw.startswith(b'\xff\xd8\xff'): return 'image/jpeg'
    if len(raw) >= 12 and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP': return 'image/webp'
    if raw[:6] in (b'GIF87a',b'GIF89a'): return 'image/gif'
    return None

def decode_image(value):
    match = re.fullmatch(r'data:(image/(?:png|jpeg|webp|gif));base64,([A-Za-z0-9+/=]+)',value)
    if not match or len(match[2]) > MAX_IMAGE*4//3+8: raise BadRequest('Ungültiges Bild oder größer als 4 MB.')
    try: raw = base64.b64decode(match[2], validate=True)
    except ValueError: raise BadRequest('Ungültige Bilddaten.')
    if len(raw)>MAX_IMAGE or image_type(raw)!=match[1]: raise BadRequest('Ungültiges Bildformat.')
    return match[1], raw

def validate_cover(value):
    if not isinstance(value,str): raise BadRequest('Ungültiges Cover.')
    if not value: return ''
    if value.startswith('data:'): decode_image(value); return value
    if len(value)>2048 or any(ord(c)<32 for c in value): raise BadRequest('Ungültige Cover-Adresse.')
    try: u=urlsplit(value); host=u.hostname
    except ValueError: raise BadRequest('Ungültige Cover-Adresse.')
    if u.scheme not in ('http','https') or not host or u.username or u.password: raise BadRequest('Cover-Adresse muss HTTP oder HTTPS verwenden.')
    return value

def clean(record, previous=None):
    if not isinstance(record,dict): raise BadRequest('Ungültiger Spieleintrag.')
    # API exposes euro amounts, database stores cents. The previous record must be public-formatted.
    src = {**(previous or {}), **record}
    result = {}
    for key, cap in [('title',240),('platform',100),('region',80),('condition',80),('completeness',80),('edition',120),('notes',10000)]:
        val=src.get(key,'')
        if not isinstance(val,str): raise BadRequest('Ungültiges Feld: '+key)
        val=val.strip()
        if len(val)>cap: raise BadRequest('Feld zu lang: '+key)
        result[key]=val
    if not result['title'] or not result['platform']: raise BadRequest('Titel und Konsole sind erforderlich.')
    status=src.get('status','owned')
    if not valid_status_id(status): raise BadRequest('Ungültiger Status.')
    result['status']=status
    play=src.get('play_status') or 'unknown'
    if not isinstance(play,str) or play not in PLAY_STATES: raise BadRequest('Ungültiger Spielfortschritt.')
    result['play_status']=play
    price=src.get('price')
    if price is None or price=='': result['price']=None
    else:
        try:
            p=Decimal(str(price).replace(',','.'))
            if not p.is_finite() or p<0 or p>1000000: raise ValueError()
            result['price']=int((p*100).quantize(Decimal('1')))
        except (InvalidOperation, ValueError, TypeError): raise BadRequest('Ungültiger Preis (0 bis 1.000.000 €).')
    date=src.get('date','')
    if not isinstance(date,str): raise BadRequest('Ungültiges Kaufdatum.')
    if date:
        try:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date): raise ValueError()
            datetime.strptime(date,'%Y-%m-%d')
        except ValueError: raise BadRequest('Kaufdatum muss JJJJ-MM-TT sein.')
    result['date']=date
    rating=src.get('rating')
    if rating is None or rating=='': result['rating']=None
    else:
        if str(rating) not in ('1','2','3','4','5'): raise BadRequest('Bewertung muss 1 bis 5 sein.')
        result['rating']=int(rating)
    result['cover']=validate_cover(src.get('cover',''))
    try: result['igdb']=json.dumps(igdb.sanitize_metadata(src.get('igdb',{})),ensure_ascii=False)
    except ValueError as exc: raise BadRequest(str(exc)) from None
    return result

def public(row, backup=False):
    d=dict(row)
    try: d['igdb']=json.loads(d.get('igdb','{}'))
    except (ValueError,TypeError): d['igdb']={}
    d['price']=d['price']/100 if d['price'] is not None else None
    if not backup and d['cover'].startswith('data:'):
        d['cover']=f"/api/games/{d['id']}/cover?v={quote(d['updated_at'])}"
    return d

def settings_clean(data):
    if not isinstance(data,dict): raise BadRequest('Ungültige Einstellungen.')
    out={**DEFAULT_SETTINGS,**{k:data[k] for k in DEFAULT_SETTINGS if k in data}}
    if out['language'] not in ('de','en') or out['theme'] not in ('dark','light') or not isinstance(out['region'],str) or out['region'] not in REGIONS: raise BadRequest('Ungültige Einstellungen.')
    for key,lo,hi in [('sidebar_width',180,460),('card_size',130,330)]:
        if type(out[key]) is not int or not lo<=out[key]<=hi:
            raise BadRequest('Ungültige Layout-Einstellungen.')
    if out['currency'] not in ('EUR','USD') or any(type(out[k]) is not bool for k in ('show_owned','show_spent')):
        raise BadRequest('Ungültige Einstellungen.')
    return out

def settings_get(con):
    return settings_clean(json.loads(con.execute('SELECT value FROM settings WHERE id=1').fetchone()[0]))

def settings_save(con,value):
    con.execute('UPDATE settings SET value=? WHERE id=1',(json.dumps(value),))

def apply_container_language(con):
    """Apply a changed Docker language setting once, never on every restart.

    Keep the last applied environment choice separate from collection settings so
    a JSON restore or an ordinary UI save cannot change the remembered choice.
    auto means the user controls the language within the application.
    """
    mode=os.environ.get('APP_LANGUAGE','auto').strip().lower() or 'auto'
    if mode not in ('auto','de','en'):
        print('Invalid APP_LANGUAGE; expected auto, de or en. Keeping stored language.',flush=True)
        return
    con.execute("CREATE TABLE IF NOT EXISTS instance_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    previous=con.execute("SELECT value FROM instance_config WHERE key='app_language'").fetchone()
    if previous and previous['value']==mode:return
    if mode in ('de','en'):
        prefs=settings_get(con)
        if prefs['language']!=mode:
            prefs['language']=mode
            settings_save(con,prefs)
            access.event(con,'System','settings_changed','',{'fields':['language']})
    con.execute("INSERT INTO instance_config(key,value) VALUES ('app_language',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(mode,))

def console_clean(data):
    if not isinstance(data,dict) or not isinstance(data.get('name'),str) or not data['name'].strip() or len(data['name'].strip())>100: raise BadRequest('Konsolenname erforderlich (maximal 100 Zeichen).')
    try: meta=igdb.sanitize_platform(data.get('igdb',{}))
    except ValueError as exc: raise BadRequest(str(exc)) from None
    logo=validate_cover(data.get('logo',meta.get('logo','')))
    # Only IGDB logos or self-contained uploaded/cached images for this hardware catalogue.
    if logo and not (logo.startswith('data:') or igdb.is_logo_url(logo)): raise BadRequest('Ungültiges Konsolenlogo.')
    photo=data.get('photo','')
    # Hardware photos are user-uploaded raster images only; legacy IGDB wordmarks remain separate.
    if not isinstance(photo,str) or (photo and not photo.startswith('data:')): raise BadRequest('Ungültiges Konsolenbild.')
    if photo: decode_image(photo)
    display_name=data.get('display_name','')
    if not isinstance(display_name,str) or len(display_name.strip())>100 or any(ord(c)<32 for c in display_name.strip()):
        raise BadRequest('Anzeigename darf maximal 100 Zeichen enthalten.')
    return {'name':data['name'].strip(),'display_name':display_name.strip(),'igdb':json.dumps(meta,ensure_ascii=False),'logo':logo,'photo':photo}

def console_public(row,backup=False):
    result=dict(row);result['igdb']=json.loads(result['igdb'])
    if not backup and result['logo'].startswith('data:'): result['logo']='/api/consoles/'+str(result['id'])+'/logo'
    if not backup and result['photo']: result['photo']='/api/consoles/'+str(result['id'])+'/photo'
    return result

def ensure_console(con,name):
    con.execute('INSERT OR IGNORE INTO consoles (name) VALUES (?)',(name,))
    return con.execute('SELECT name FROM consoles WHERE name=? COLLATE NOCASE',(name,)).fetchone()['name']

def console_upsert(con,record):
    con.execute('INSERT INTO consoles (name,igdb,logo,photo,display_name) VALUES (?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET igdb=excluded.igdb,logo=excluded.logo,photo=excluded.photo,display_name=excluded.display_name',(record['name'],record['igdb'],record['logo'],record['photo'],record['display_name']))
    return con.execute('SELECT * FROM consoles WHERE name=? COLLATE NOCASE',(record['name'],)).fetchone()

def duplicate_key(value):
    # Ignore casing, Unicode compatibility differences and repeated whitespace.
    return ' '.join(unicodedata.normalize('NFKC',value).casefold().split())

def duplicate_matches(con, candidate, previous=None):
    """Warn on title OR IGDB identity for the same console; never on another console."""
    platform_ids={duplicate_key(name):pid for name,pid in igdb.PLATFORM_IDS.items()}
    for row in con.execute("SELECT name, CASE WHEN json_valid(igdb) THEN json_extract(igdb,'$.id') END AS pid FROM consoles"):
        if igdb.posint(row['pid']): platform_ids[duplicate_key(row['name'])]=row['pid']
    def identity(record):
        return duplicate_key(record['platform']),duplicate_key(record['title']),json.loads(record['igdb']).get('id')
    def matches(left,right):
        lp,lt,li=left;rp,rt,ri=right
        same_platform=lp==rp or bool(platform_ids.get(lp) and platform_ids.get(lp)==platform_ids.get(rp))
        return same_platform and (lt==rt or bool(li and li==ri))
    target=identity(candidate)
    old=identity(previous) if previous is not None else None
    if old==target:return [] # Changing notes/status/condition on an existing entry never warns.
    duplicates=[]
    for row in con.execute("""SELECT id,title,platform,status,region,edition,
            CASE WHEN json_valid(igdb) THEN json_extract(igdb,'$.id') END AS igdb_id
            FROM games ORDER BY id"""):
        if previous is not None and row['id']==previous['id']:continue
        other=(duplicate_key(row['platform']),duplicate_key(row['title']),row['igdb_id'])
        # Warn only about newly introduced matches when editing an existing record.
        if matches(target,other) and not (old and matches(old,other)):
            duplicates.append({k:row[k] for k in ('id','title','platform','status','region','edition')})
    return duplicates

def duplicate_warning(con, candidate, request, previous=None):
    matches=duplicate_matches(con,candidate,previous)
    confirmed=request.get('confirm_duplicate_ids',[])
    if not isinstance(confirmed,list) or len(confirmed)>MAX_RECORDS or any(type(i) is not int or i<=0 for i in confirmed):
        raise BadRequest('Ungültige Duplikatbestätigung.')
    if set(m['id'] for m in matches).issubset(set(confirmed)):return None
    return {'error':'Spiel bereits vorhanden.','code':'duplicate_game','matches':matches}

STATUS_DEFAULTS={'owned':'Im Besitz','wanted':'Wunschliste','ordered':'Bestellt','sold':'Verkauft'}
def valid_status_id(value):
    return isinstance(value,str) and (value in STATUS_DEFAULTS or bool(re.fullmatch(r's_[a-f0-9]{32}',value)))

def validate_status(con,key):
    if not con.execute('SELECT 1 FROM game_statuses WHERE id=?',(key,)).fetchone():raise BadRequest('Ungültiger Status.')

def status_label(value):
    if not isinstance(value,str) or not value.strip() or len(value.strip())>48 or any(not c.isprintable() for c in value):
        raise BadRequest('Statusname muss 1 bis 48 Zeichen enthalten.')
    return value.strip()

STATUS_ICONS={'check','heart','arrow','minus','dot','star','clean','tools','test','gamepad','box','clock','cart','tag','truck','gift','lock','flag','book','disc','sparkles','search','warning','fire','calendar','lightning','question'}
def status_icon(value):
    if not isinstance(value,str) or (value and value not in STATUS_ICONS):
        raise BadRequest('Ungültiges Statussymbol.')
    return value

def status_rows(con):
    return [dict(row) for row in con.execute("""SELECT s.id,s.label,s.position,s.icon,
        (SELECT COUNT(*) FROM games WHERE status=s.id) AS count FROM game_statuses s ORDER BY s.position,s.id""")]

def effective_status_label(key,label):return label or STATUS_DEFAULTS.get(key,key)
def check_status_name(con,name,skip=None):
    for row in status_rows(con):
        if row['id']!=skip and duplicate_key(effective_status_label(row['id'],row['label']))==duplicate_key(name):
            raise BadRequest('Dieser Statusname existiert bereits.')

def restore_statuses(value):
    if not isinstance(value,list) or len(value)>100:raise BadRequest('Ungültige Status im Backup.')
    result=[];ids=set();labels=set()
    for entry in value:
        if not isinstance(entry,dict) or not valid_status_id(entry.get('id')) or entry['id'] in ids:raise BadRequest('Ungültige Status im Backup.')
        key=entry['id'];label=entry.get('label','')
        if not isinstance(label,str) or (key=='owned' and label):raise BadRequest('Ungültige Status im Backup.')
        if label or key not in STATUS_DEFAULTS:label=status_label(label)
        normalized=duplicate_key(effective_status_label(key,label))
        if normalized in labels:raise BadRequest('Ungültige Status im Backup.')
        ids.add(key);labels.add(normalized);result.append((key,label,len(result),status_icon(entry.get('icon',''))))
    if 'owned' not in ids:raise BadRequest('Ungültige Status im Backup.')
    return result

def restore_legacy_statuses(con,records):
    """Old backups lacked a catalogue. Restore only missing standard statuses actually used."""
    rows=status_rows(con)
    ids={row['id'] for row in rows}
    labels={duplicate_key(effective_status_label(row['id'],row['label'])) for row in rows}
    needed={record['status'] for record in records}
    for key,default in STATUS_DEFAULTS.items():
        if key not in needed or key in ids:continue
        if len(ids)>=100:raise BadRequest('Maximale Statuszahl erreicht.')
        label='';candidate=default;index=1
        while duplicate_key(candidate) in labels:
            candidate=f'{default} (Import {index})';index+=1
            label=candidate
        con.execute('INSERT INTO game_statuses (id,label,position) VALUES (?,?,(SELECT COALESCE(MAX(position),-1)+1 FROM game_statuses))',(key,label))
        ids.add(key);labels.add(duplicate_key(candidate))

def require_password_confirmation(data):
    if not isinstance(data,dict) or not access.valid_password(data.get('password')):
        raise BadRequest('Das neue Passwort muss 10 bis 256 Zeichen enthalten.')
    if not isinstance(data.get('password_confirmation'),str) or data['password_confirmation']!=data['password']:
        raise BadRequest('Die Passwörter stimmen nicht überein.')

def insert(con, data):
    validate_status(con,data['status'])
    data['platform']=ensure_console(con,data['platform'])
    if con.execute('SELECT COUNT(*) FROM games').fetchone()[0]>=MAX_RECORDS: raise BadRequest('Maximale Sammlungsgröße erreicht.')
    stamp=now()
    cur=con.execute(f"INSERT INTO games ({','.join(FIELDS)},created_at,updated_at) VALUES ({','.join(['?']*(len(FIELDS)+2))})",[data[k] for k in FIELDS]+[stamp,stamp])
    return con.execute('SELECT * FROM games WHERE id=?',(cur.lastrowid,)).fetchone()

def normalized(value): return ' '.join(re.findall(r'[\w]+',unicodedata.normalize('NFKD',value).casefold(),re.UNICODE))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

OPENER=build_opener(NoRedirect())

def boxart_base(platform):
    system=PLATFORM_MAP.get(platform)
    if not system: raise BadRequest('Für dieses System ist keine Online-Coversuche verfügbar. Eigene Cover können hinzugefügt werden.')
    return COVER_HOST+quote(system,safe='')+'/Named_Boxarts/'

class Links(HTMLParser):
    def __init__(self): super().__init__(); self.files=[]
    def handle_starttag(self,tag,attrs):
        if tag!='a': return
        value=dict(attrs).get('href','')
        path=unquote(value)
        if path.lower().endswith('.png') and '/' not in path and '\\' not in path and len(path)<400: self.files.append(path)

def cover_lookup(platform, query, region):
    base=boxart_base(platform)
    if len(query.strip())<2: raise BadRequest('Mindestens zwei Buchstaben zur Suche eingeben.')
    with COVER_LOCK: cache=COVER_CACHE.get(platform)
    if cache and time.time()-cache[0]<86400: names=cache[1]
    else:
        try:
            with OPENER.open(Request(base,headers={'User-Agent':'PixelArchive/1.0','Accept':'text/html'}),timeout=10) as res:
                body=res.read(12*1024*1024+1)
            if len(body)>12*1024*1024: raise ValueError('Index too large')
            parser=Links(); parser.feed(body.decode('utf-8','replace')); names=list(set(parser.files))
            if not names: raise ValueError('Empty index')
            with COVER_LOCK: COVER_CACHE[platform]=(time.time(),names)
        except (URLError, OSError, ValueError):
            # Direct name guesses still work if only the index is unavailable; the UI validates image loading.
            q=re.sub(r'[&*/:<>?\\|]','_',query.strip())
            variants=[q]
            for article in ('The ','A '):
                if q.startswith(article): variants.append(q[len(article):]+', '+article.strip())
            preferred={'PAL':'Europe','NTSC-U':'USA','NTSC-J':'Japan'}.get(region,'Europe')
            candidates=[f'{v} ({r}).png' for v in variants for r in dict.fromkeys([preferred,'Europe','USA','World','Japan'])]
            return {'partial':True,'results':[cover_result(base,n) for n in candidates[:12]]}
    q=normalized(query); tokens=q.split(); preferred={'PAL':'europe','NTSC-U':'usa','NTSC-J':'japan'}.get(region,'')
    scored=[]
    for name in names:
        plain=re.sub(r'\s*\([^)]*\)|\s*\[[^]]*\]','',name[:-4]).strip()
        norm=normalized(plain)
        if not all(t in norm for t in tokens): continue
        score=100 if norm==q else 80 if norm.startswith(q) else 60 if q in norm else 40
        score-=min(abs(len(norm)-len(q)),30)
        if preferred and preferred in name.lower(): score+=8
        elif 'europe' in name.lower() or 'world' in name.lower(): score+=3
        scored.append((score,name))
    scored.sort(key=lambda t:(-t[0],t[1]))
    return {'partial':False,'results':[cover_result(base,n) for _,n in scored[:25]]}

def cover_result(base,name):
    stem=name[:-4]
    title=re.sub(r'\s*\([^)]*\)|\s*\[[^]]*\]','',stem).strip()
    for article in ('The','A','An'):
        if title.endswith(', '+article): title=article+' '+title[:-len(article)-2]; break
    return {'name':stem,'title':title,'url':base+quote(name,safe='')}

def download_cover(url):
    # Only trusted and strictly bounded IGDB / Libretro image paths. Never fetch arbitrary URLs.
    igdb_image=igdb.is_image_url(url) or igdb.is_logo_url(url)
    if not igdb_image:
        if not isinstance(url,str) or not any(url.startswith(boxart_base(p)) for p in PLATFORM_MAP): raise BadRequest('Nur IGDB- und Libretro-Cover können direkt gespeichert werden.')
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.netloc!='thumbnails.libretro.com' or parsed.query or parsed.fragment or not parsed.path.lower().endswith('.png') or '..' in unquote(parsed.path).split('/'):
            raise BadRequest('Ungültige Libretro-Adresse.')
    try:
        with OPENER.open(Request(url,headers={'User-Agent':'PixelArchive/2.0','Accept':'image/*'}),timeout=10) as res:
            raw=res.read(MAX_IMAGE+1)
        kind=image_type(raw)
        if not kind or len(raw)>MAX_IMAGE: raise ValueError()
        return f'data:{kind};base64,'+base64.b64encode(raw).decode('ascii')
    except (OSError,ValueError): raise BadRequest('Cover konnte nicht lokal gespeichert werden. Du kannst es als Link übernehmen oder selbst hochladen.')

DEMO=[
 ('Super Mario Bros.','NES','owned','PAL','Nur Modul','Super Mario Bros. (World)'),
 ('The Legend of Zelda','NES','owned','NTSC-U','Komplett (CIB)','Legend of Zelda, The (USA)'),
 ('Super Mario World','SNES','owned','PAL','Komplett (CIB)','Super Mario World (USA)'),
 ('Donkey Kong Country','SNES','wanted','PAL','','Donkey Kong Country (USA)'),
 ('Super Mario 64','Nintendo 64','owned','PAL','Nur Modul','Super Mario 64 (USA)'),
 ('Mario Kart 64','Nintendo 64','wanted','NTSC-U','','Mario Kart 64 (USA)'),
 ('The Legend of Zelda: Ocarina of Time','Nintendo 64','wanted','NTSC-U','','Legend of Zelda, The - Ocarina of Time (USA)'),
 ('Tetris','Game Boy','owned','PAL','Nur Modul','Tetris (World)')
]

class Handler(BaseHTTPRequestHandler):
    server_version='PixelArchive/'+VERSION
    def log_message(self, fmt,*args): print(f'{self.address_string()} {fmt % args}',flush=True)
    def send(self,status,data,mime='application/json; charset=utf-8',extra=None):
        if isinstance(data,str): data=data.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data: https: http:; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if extra:
            for k,v in extra.items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def json(self,status,obj,extra=None): self.send(status,json.dumps(obj,ensure_ascii=False),extra=extra)
    def current_user(self):
        with db() as con:return access.session_user(con,access.get_token(self.headers.get('Cookie')))
    def require_admin(self):
        if not self.user or self.user['role']!='admin':raise Forbidden()
    def event(self,con,action,subject='',details=None):
        access.event(con,self.user['username'] if self.user else 'System',action,subject,details)
    def redirect(self,path):
        return self.send(303,b'',extra={'Location':path})
    def secure_cookie(self):
        return isinstance(self.connection,ssl.SSLSocket) or os.environ.get('TLS_ENABLED')=='1'
    def auth(self):
        self.user=self.current_user()
        if self.user:return True
        self.json(401,{'error':'Anmeldung erforderlich.'});return False
    def body(self,limit=MAX_BODY):
        if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json': raise BadRequest('Nur JSON wird akzeptiert.')
        try: size=int(self.headers.get('Content-Length','0'))
        except ValueError: raise BadRequest('Ungültige Anfrage.')
        if not 0<size<=limit: raise BadRequest('Anfrage leer oder größer als 100 MB.')
        try: return json.loads(self.rfile.read(size))
        except (ValueError,UnicodeDecodeError): raise BadRequest('Ungültige JSON-Daten.')
    def do_GET(self): self.run('GET')
    def do_POST(self): self.run('POST')
    def do_PUT(self): self.run('PUT')
    def do_DELETE(self): self.run('DELETE')
    def run(self,method):
        try:
            p=urlsplit(self.path); path=p.path; query=parse_qs(p.query)
            if method=='GET' and path=='/health':
                with db() as con: con.execute('SELECT 1')
                return self.json(200,{'ok':True,'version':VERSION})
            if method in ('POST','PUT','DELETE'):
                origin=self.headers.get('Origin')
                if self.headers.get('Sec-Fetch-Site')=='cross-site' or (origin and (urlsplit(origin).scheme not in ('https','http') or urlsplit(origin).netloc!=self.headers.get('Host'))):
                    raise Forbidden()
                if path!='/api/login' and not self.current_user():return self.json(401,{'error':'Anmeldung erforderlich.'})
                data=self.body(8192 if path=='/api/login' else MAX_BODY)
            else:data={}
            self.user=None
            if method=='GET' and path in ('/','/login','/app.js','/i18n.js','/hardware.js','/style.css','/login.css','/login.js','/platforms.json','/favicon.svg'):
                if path in ('/','/login'):
                    logged_in=bool(self.current_user())
                    if path=='/' and not logged_in:return self.redirect('/login')
                    if path=='/login' and logged_in:return self.redirect('/')
                file={'/':'static/index.html','/login':'static/login.html','/platforms.json':'platforms.json'}.get(path,'static'+path)
                mime='text/html; charset=utf-8' if path in ('/','/login') else 'text/javascript; charset=utf-8' if path.endswith('.js') else 'text/css; charset=utf-8' if path.endswith('.css') else 'application/json' if path.endswith('.json') else 'image/svg+xml'
                return self.send(200,(ROOT/file).read_bytes(),mime)
            if method=='GET' and re.fullmatch(r'/pixel/[a-z0-9-]+\.png',path):
                # Only packaged pixel sprites; paths cannot escape static/pixel.
                sprite=ROOT/'static'/'pixel'/path.rsplit('/',1)[1]
                if not sprite.is_file(): raise NotFound()
                return self.send(200,sprite.read_bytes(),'image/png')
            if path=='/api/session' and method=='GET':
                with db() as con:
                    user=access.session_user(con,access.get_token(self.headers.get('Cookie')))
                    configured=bool(con.execute('SELECT 1 FROM users LIMIT 1').fetchone())
                    prefs=settings_get(con)
                return self.json(200,{'user':user,'configured':configured,'language':prefs['language'],'theme':prefs['theme']})
            if path=='/api/login' and method=='POST':
                if not isinstance(data,dict):raise BadRequest('Ungültige Anfrage.')
                username=data.get('username','');password=data.get('password','')
                if not access.valid_name(username) or not isinstance(password,str) or not 1<=len(password)<=256:
                    return self.json(401,{'error':'Benutzername oder Passwort ist falsch.'})
                ip=self.client_address[0]
                if not access.allow_attempt(ip,username):return self.json(429,{'error':'Zu viele Anmeldeversuche. Bitte warte fünf Minuten.'})
                with db() as con:
                    row=con.execute('SELECT * FROM users WHERE username=? COLLATE NOCASE',(username,)).fetchone()
                dummy='pbkdf2_sha256$600000$00000000000000000000000000000000$'+'0'*64
                valid=access.verify_password(password,row['password_hash'] if row else dummy)
                if not row or not valid:
                    with db() as con:access.event(con,'System','login_failed')
                    return self.json(401,{'error':'Benutzername oder Passwort ist falsch.'})
                with db() as con:
                    con.execute('BEGIN IMMEDIATE')
                    current=con.execute('SELECT username,password_hash FROM users WHERE id=?',(row['id'],)).fetchone()
                    if not current or current['password_hash']!=row['password_hash']:return self.json(401,{'error':'Benutzername oder Passwort ist falsch.'})
                    access.clear_session(con,access.get_token(self.headers.get('Cookie')))
                    token=access.create_session(con,row['id'])
                    access.event(con,current['username'],'login')
                access.reset_attempt(ip,username)
                return self.json(200,{'ok':True},{'Set-Cookie':access.cookie_header(token,self.secure_cookie())})
            if not self.auth():return
            if path=='/api/logout' and method=='POST':
                with db() as con:
                    access.clear_session(con,access.get_token(self.headers.get('Cookie')))
                    self.event(con,'logout')
                return self.json(200,{'ok':True},{'Set-Cookie':access.cookie_header('',self.secure_cookie(),True)})
            if path=='/api/account/password' and method=='PUT':
                if not isinstance(data,dict) or not access.valid_password(data.get('password')) or not isinstance(data.get('current_password'),str) or len(data['current_password'])>256:
                    raise BadRequest('Das neue Passwort muss 10 bis 256 Zeichen enthalten.')
                require_password_confirmation(data)
                change_key='password-change:'+self.client_address[0]
                if not access.allow_attempt(change_key,self.user['username']):return self.json(429,{'error':'Zu viele Anmeldeversuche. Bitte warte fünf Minuten.'})
                with db() as con:
                    con.execute('BEGIN IMMEDIATE')
                    row=con.execute('SELECT password_hash FROM users WHERE id=?',(self.user['id'],)).fetchone()
                    if not row or not access.verify_password(data['current_password'],row['password_hash']):raise BadRequest('Das aktuelle Passwort ist falsch.')
                    con.execute('UPDATE users SET password_hash=? WHERE id=?',(access.hash_password(data['password']),self.user['id']))
                    con.execute('DELETE FROM sessions WHERE user_id=?',(self.user['id'],))
                    token=access.create_session(con,self.user['id'])
                    self.event(con,'password_changed')
                access.reset_attempt(change_key,self.user['username'])
                return self.json(200,{'ok':True},{'Set-Cookie':access.cookie_header(token,self.secure_cookie())})
            if path=='/api/users':
                self.require_admin()
                if method=='GET':
                    with db() as con:users=[dict(r) for r in con.execute('SELECT id,username,role,created_at FROM users ORDER BY username COLLATE NOCASE')]
                    return self.json(200,users)
                if method=='POST':
                    if not isinstance(data,dict) or not access.valid_name(data.get('username')) or not access.valid_password(data.get('password')) or data.get('role') not in ('admin','member'):
                        raise BadRequest('Benutzername, Rolle und Passwort (10 bis 256 Zeichen) sind erforderlich.')
                    require_password_confirmation(data)
                    with db() as con:
                        con.execute('BEGIN IMMEDIATE')
                        if con.execute('SELECT 1 FROM users WHERE username=? COLLATE NOCASE',(data['username'],)).fetchone():raise BadRequest('Dieser Benutzername existiert bereits.')
                        if con.execute('SELECT COUNT(*) FROM users').fetchone()[0]>=100:raise BadRequest('Maximale Benutzerzahl erreicht.')
                        con.execute('INSERT INTO users(username,password_hash,role,created_at) VALUES (?,?,?,?)',(data['username'],access.hash_password(data['password']),data['role'],now()))
                        self.event(con,'user_created',data['username'])
                    return self.json(201,{'ok':True})
            account=re.fullmatch(r'/api/users/(\d+)',path)
            if account and method in ('PUT','DELETE'):
                self.require_admin();uid=int(account[1])
                if uid>9223372036854775807:raise NotFound()
                if uid==self.user['id']:raise BadRequest('Das eigene Konto kann hier nicht gelöscht oder zurückgesetzt werden.')
                with db() as con:
                    con.execute('BEGIN IMMEDIATE')
                    actor=con.execute('SELECT role FROM users WHERE id=?',(self.user['id'],)).fetchone()
                    if not actor or actor['role']!='admin':raise Forbidden()
                    row=con.execute('SELECT username,role FROM users WHERE id=?',(uid,)).fetchone()
                    if not row:raise NotFound()
                    if method=='DELETE':
                        if row['role']=='admin' and con.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]<=1:raise BadRequest('Der letzte Administrator kann nicht gelöscht werden.')
                        con.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
                        con.execute('DELETE FROM users WHERE id=?',(uid,))
                        self.event(con,'user_deleted',row['username'])
                    else:
                        require_password_confirmation(data)
                        con.execute('UPDATE users SET password_hash=? WHERE id=?',(access.hash_password(data['password']),uid))
                        con.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
                        self.event(con,'password_reset',row['username'])
                return self.json(200,{'ok':True})
            if path=='/api/activity':
                if method=='GET':
                    try:before=int(query.get('before',['9223372036854775807'])[0])
                    except ValueError:raise BadRequest('Ungültige Anfrage.')
                    if not 0<before<=9223372036854775807:raise BadRequest('Ungültige Anfrage.')
                    with db() as con:rows=[dict(r) for r in con.execute('SELECT * FROM activity WHERE id<? ORDER BY id DESC LIMIT 101',(before,))]
                    for row in rows:row['details']=json.loads(row['details'])
                    return self.json(200,{'entries':rows[:100],'more':len(rows)>100})
                if method=='DELETE':
                    self.require_admin()
                    if not isinstance(data,dict) or data.get('confirm') is not True:raise BadRequest('Bitte bestätige das Leeren des Protokolls.')
                    with db() as con:
                        con.execute('DELETE FROM activity')
                        self.event(con,'activity_cleared')
                    return self.json(200,{'ok':True})
            if path=='/api/statuses':
                if method=='GET':
                    with db() as con:rows=status_rows(con)
                    return self.json(200,rows)
                if method=='POST':
                    self.require_admin();name=status_label(data.get('label') if isinstance(data,dict) else None)
                    icon=status_icon(data.get('icon',''))
                    with db() as con:
                        con.execute('BEGIN IMMEDIATE')
                        check_status_name(con,name)
                        if con.execute('SELECT COUNT(*) FROM game_statuses').fetchone()[0]>=100:raise BadRequest('Maximale Statuszahl erreicht.')
                        key='s_'+secrets.token_hex(16)
                        con.execute('INSERT INTO game_statuses (id,label,position,icon) VALUES (?,?,(SELECT COALESCE(MAX(position),-1)+1 FROM game_statuses),?)',(key,name,icon))
                        self.event(con,'status_created',name,{'icon':icon})
                    return self.json(201,{'id':key,'label':name,'icon':icon})
            sm=re.fullmatch(r'/api/statuses/(owned|wanted|ordered|sold|s_[a-f0-9]{32})',path)
            if sm and method in ('PUT','DELETE'):
                self.require_admin();key=sm[1]
                with db() as con:
                    con.execute('BEGIN IMMEDIATE')
                    row=con.execute('SELECT label,icon FROM game_statuses WHERE id=?',(key,)).fetchone()
                    if not row:raise NotFound()
                    used=bool(con.execute('SELECT 1 FROM games WHERE status=? LIMIT 1',(key,)).fetchone())
                    old=effective_status_label(key,row['label'])
                    if method=='DELETE':
                        if key=='owned':raise BadRequest('Dieser Standardstatus ist geschützt.')
                        if used:raise BadRequest('Dieser Status wird noch von Spielen verwendet.')
                        con.execute('DELETE FROM game_statuses WHERE id=?',(key,));self.event(con,'status_deleted',old)
                    else:
                        if not isinstance(data,dict) or not any(k in data for k in ('label','icon')):raise BadRequest('Ungültiger Status.')
                        name=status_label(data['label']) if 'label' in data else old
                        icon=status_icon(data['icon']) if 'icon' in data else row['icon']
                        renamed=name!=old
                        if renamed:
                            if key=='owned':raise BadRequest('Dieser Standardstatus ist geschützt.')
                            if used:raise BadRequest('Dieser Status wird noch von Spielen verwendet.')
                            check_status_name(con,name,key)
                        con.execute('UPDATE game_statuses SET label=?,icon=? WHERE id=?',(name if renamed else row['label'],icon,key))
                        if renamed:self.event(con,'status_renamed',old,{'new':name})
                        if icon!=row['icon']:self.event(con,'status_icon_changed',name,{'icon':icon})
                return self.json(200,{'ok':True})
            if path=='/api/games':
                if method=='GET':
                    with db() as con:
                        cols=','.join(k for k in FIELDS if k!='cover')
                        rows=con.execute(f"SELECT id,{cols},CASE WHEN substr(cover,1,5)='data:' THEN 'data:' ELSE cover END AS cover,created_at,updated_at FROM games ORDER BY updated_at DESC,id DESC").fetchall()
                    return self.json(200,[public(r) for r in rows])
                if method=='POST':
                    cleaned=clean(data)
                    with db() as con:
                        # Serialize the check and write: two open browser tabs cannot silently add duplicates.
                        con.execute('BEGIN IMMEDIATE')
                        validate_status(con,cleaned['status'])
                        warning=duplicate_warning(con,cleaned,data)
                        if warning:return self.json(409,warning)
                        row=insert(con,cleaned)
                        self.event(con,'game_created',row['title'],{'platform':row['platform']})
                    return self.json(201,public(row))
            match=re.fullmatch(r'/api/games/(\d+)(/cover)?',path)
            if match:
                gid=int(match[1]); is_cover=bool(match[2])
                if gid>9223372036854775807: raise NotFound()
                with db() as con:
                    if not is_cover and method in ('PUT','DELETE'):con.execute('BEGIN IMMEDIATE')
                    row=con.execute('SELECT * FROM games WHERE id=?',(gid,)).fetchone()
                    if row is None: raise NotFound()
                    if is_cover and method=='GET' and row['cover'].startswith('data:'):
                        mime,raw=decode_image(row['cover']); return self.send(200,raw,mime)
                    if not is_cover and method=='GET': return self.json(200,public(row))
                    if not is_cover and method=='PUT':
                        cleaned=clean(data,public(row,backup=True))
                        validate_status(con,cleaned['status'])
                        warning=duplicate_warning(con,cleaned,data,row)
                        if warning:return self.json(409,warning)
                        cleaned['platform']=ensure_console(con,cleaned['platform'])
                        con.execute(f"UPDATE games SET {','.join(k+'=?' for k in FIELDS)}, updated_at=? WHERE id=?",[cleaned[k] for k in FIELDS]+[now(),gid]); new=con.execute('SELECT * FROM games WHERE id=?',(gid,)).fetchone()
                        self.event(con,'game_updated',new['title'],{'platform':new['platform']})
                        if row['status']!=new['status']:
                            labels={r['id']:effective_status_label(r['id'],r['label']) for r in status_rows(con)}
                            self.event(con,'game_status',new['title'],{'from':labels.get(row['status'],row['status']),'to':labels.get(new['status'],new['status'])})
                        con.commit(); return self.json(200,public(new))
                    if not is_cover and method=='DELETE':
                        con.execute('DELETE FROM games WHERE id=?',(gid,)); self.event(con,'game_deleted',row['title'],{'platform':row['platform']}); con.commit(); return self.json(200,{'ok':True})
            if path=='/api/storage' and method=='GET':
                self.require_admin()
                return self.json(200,{'source':os.environ.get('PIXELARCHIVE_DATA_PATH',''),'container_path':str(DATA),'database':DB.name})
            if path=='/api/settings':
                if method=='GET':
                    with db() as con: value=settings_get(con)
                    return self.json(200,value)
                if method=='PUT':
                    self.require_admin()
                    if not isinstance(data,dict): raise BadRequest('Ungültige Einstellungen.')
                    with db() as con:
                        # Serialize read/merge/write so a sidebar resize does not overwrite language, theme or region.
                        con.execute('BEGIN IMMEDIATE')
                        old=settings_get(con)
                        value=settings_clean({**old,**data})
                        settings_save(con,value)
                        changes=[k for k in value if value[k]!=old[k]]
                        if changes:self.event(con,'settings_changed','',{'fields':changes})
                    return self.json(200,value)
            if path=='/api/consoles':
                if method=='GET':
                    with db() as con: rows=[console_public(r) for r in con.execute('SELECT * FROM consoles ORDER BY name COLLATE NOCASE')]
                    return self.json(200,rows)
                if method=='POST':
                    value=console_clean(data)
                    with db() as con:
                        old=con.execute('SELECT * FROM consoles WHERE name=? COLLATE NOCASE',(value['name'],)).fetchone()
                        if old:
                            old_meta=json.loads(old['igdb']);new_meta=json.loads(value['igdb'])
                            # Manual duplicates and unchanged cached logos must never erase existing metadata.
                            if not new_meta and old_meta:
                                value['igdb']=old['igdb'];value['logo']=old['logo']
                            elif old_meta.get('id')==new_meta.get('id') and 'logo' not in data and old['logo']:
                                value['logo']=old['logo']
                            if 'photo' not in data: value['photo']=old['photo']
                            if 'display_name' not in data: value['display_name']=old['display_name']
                        row=console_upsert(con,value)
                        self.event(con,'console_updated' if old else 'console_created',row['display_name'] or row['name'])
                    return self.json(201,console_public(row))
            match_console=re.fullmatch(r'/api/consoles/(\d+)(/logo|/photo)?',path)
            if match_console:
                cid=int(match_console[1])
                if cid>9223372036854775807: raise NotFound()
                with db() as con:
                    if method=='DELETE' and not match_console[2]:con.execute('BEGIN IMMEDIATE')
                    row=con.execute('SELECT * FROM consoles WHERE id=?',(cid,)).fetchone()
                    if row is None: raise NotFound()
                    if match_console[2] and method=='GET':
                        value=row[match_console[2][1:]]
                        if not value.startswith('data:'): raise NotFound()
                        mime,raw=decode_image(value);return self.send(200,raw,mime)
                    if not match_console[2] and method=='DELETE':
                        ids=[r[0] for r in con.execute('SELECT id FROM games WHERE platform=? COLLATE NOCASE ORDER BY id',(row['name'],))]
                        confirmed=data.get('confirm_game_ids',[]) if isinstance(data,dict) else []
                        if not isinstance(confirmed,list) or len(confirmed)>MAX_RECORDS or any(type(i) is not int or i<=0 for i in confirmed):raise BadRequest('Ungültige Löschbestätigung.')
                        if ids and set(ids)!=set(confirmed):
                            return self.json(409,{'error':'Diese Konsole enthält noch Spiele.','code':'console_has_games','count':len(ids),'game_ids':ids})
                        con.execute('DELETE FROM games WHERE platform=? COLLATE NOCASE',(row['name'],))
                        con.execute('DELETE FROM consoles WHERE id=?',(cid,))
                        self.event(con,'console_deleted',row['display_name'] or row['name'],{'count':len(ids)})
                        con.commit();return self.json(200,{'ok':True,'deleted_games':len(ids)})
            if path=='/api/igdb/platforms' and method=='POST':
                if not isinstance(data,dict) or not isinstance(data.get('q'),str): raise BadRequest('Ungültige IGDB-Suche.')
                return self.json(200,igdb.platform_search(data['q']))
            if path=='/api/consoles/sync' and method=='POST':
                # Fetch known IDs in one batch, never call a remote service while a DB write lock is held.
                with db() as con:
                    platform_ids=dict(igdb.PLATFORM_IDS)
                    for game in con.execute('SELECT platform,igdb FROM games'):
                        for entry in json.loads(game['igdb']).get('platforms',[]):
                            if entry.get('label')==game['platform'] and igdb.posint(entry.get('id')): platform_ids[game['platform']]=entry['id']
                    pending=[(r['name'],platform_ids[r['name']]) for r in con.execute('SELECT * FROM consoles') if not json.loads(r['igdb']).get('id') and r['name'] in platform_ids]
                records={p['id']:p for p in igdb.platforms_by_ids([i for _,i in pending])}
                with db() as con:
                    count=0
                    for name,pid in pending:
                        if pid not in records: continue
                        meta=records[pid]
                        row=con.execute('SELECT * FROM consoles WHERE name=? COLLATE NOCASE',(name,)).fetchone()
                        if row and not json.loads(row['igdb']).get('id'):
                            con.execute('UPDATE consoles SET igdb=?,logo=? WHERE id=?',(json.dumps(meta,ensure_ascii=False),row['logo'] or meta.get('logo',''),row['id']));count+=1
                    if count:self.event(con,'consoles_synced','',{'count':count})
                return self.json(200,{'count':count})
            if path=='/api/igdb/status' and method=='GET':
                return self.json(200,{'configured':igdb.configured()})
            if path=='/api/igdb/search' and method=='POST':
                if not isinstance(data,dict) or not isinstance(data.get('q'),str) or not isinstance(data.get('platform',''),str): raise BadRequest('Ungültige IGDB-Suche.')
                platform=data.get('platform','')
                with db() as con:
                    c=con.execute('SELECT igdb FROM consoles WHERE name=? COLLATE NOCASE',(platform,)).fetchone()
                    pid=json.loads(c['igdb']).get('id') if c else None
                return self.json(200,igdb.search(data['q'],platform,pid))
            if path=='/api/covers' and method=='GET':
                get=lambda k:query.get(k,[''])[0]
                return self.json(200,cover_lookup(get('platform'),get('q')[:240],get('region')))
            if path=='/api/covers/cache' and method=='POST': return self.json(200,{'cover':download_cover(data.get('url') if isinstance(data,dict) else '')})
            if path=='/api/backup' and method=='GET':
                with db() as con:
                    records=[public(r,True) for r in con.execute('SELECT * FROM games ORDER BY id')]
                    hardware=[console_public(r,True) for r in con.execute('SELECT * FROM consoles ORDER BY id')]
                    prefs=settings_get(con)
                    statuses=[{k:r[k] for k in ('id','label','position','icon')} for r in status_rows(con)]
                    self.event(con,'backup_created','',{'count':len(records)})
                return self.json(200,{'format':'pixelarchive','version':1,'exported_at':now(),'games':records,'consoles':hardware,'settings':prefs,'statuses':statuses},{'Content-Disposition':'attachment; filename="PixelArchive-backup.json"'})
            if path=='/api/restore' and method=='POST':
                self.require_admin()
                if not isinstance(data,dict) or data.get('format') not in ('pixelarchive','pixelarchiv') or data.get('version')!=1 or not isinstance(data.get('games'),list) or len(data['games'])>MAX_RECORDS: raise BadRequest('Dies ist kein gültiges PixelArchive-Backup.')
                records=[clean(r) for r in data['games']]
                hardware=None
                if 'consoles' in data:
                    if not isinstance(data['consoles'],list) or len(data['consoles'])>15000: raise BadRequest('Ungültige Konsolen im Backup.')
                    hardware=[console_clean(r) for r in data['consoles']]
                prefs=settings_clean(data['settings']) if 'settings' in data else None
                statuses=restore_statuses(data['statuses']) if 'statuses' in data else None
                with db() as con:
                    con.execute('BEGIN IMMEDIATE')
                    con.execute('DELETE FROM games')
                    if statuses is not None:
                        con.execute('DELETE FROM game_statuses')
                        con.executemany('INSERT INTO game_statuses (id,label,position,icon) VALUES (?,?,?,?)',statuses)
                    else:restore_legacy_statuses(con,records)
                    if hardware is not None:
                        con.execute('DELETE FROM consoles')
                        for item in hardware: console_upsert(con,item)
                    for record in records: insert(con,record)
                    if prefs is not None: settings_save(con,prefs)
                    self.event(con,'backup_restored','',{'count':len(records)})
                return self.json(200,{'count':len(records)})
            if path=='/api/export.csv' and method=='GET':
                buf=io.StringIO(); writer=csv.DictWriter(buf,fieldnames=CSV_FIELDS,delimiter=';'); writer.writeheader()
                with db() as con:
                    for row in con.execute('SELECT * FROM games ORDER BY platform,title'):
                        r=public(row,True); r={k:r[k] for k in CSV_FIELDS}
                        if r['cover'].startswith('data:'): r['cover']=''
                        # Spreadsheet formula injection prevention. Leading apostrophe is removed on reimport.
                        for k,v in r.items():
                            if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')): r[k]="'"+v
                        writer.writerow(r)
                    self.event(con,'csv_exported')
                return self.send(200,'\ufeff'+buf.getvalue(),'text/csv; charset=utf-8',{'Content-Disposition':'attachment; filename="PixelArchive.csv"'})
            if path=='/api/import.csv' and method=='POST':
                if not isinstance(data,dict) or not isinstance(data.get('csv'),str): raise BadRequest('CSV-Datei fehlt.')
                txt=data['csv'].lstrip('\ufeff')
                try: dialect=csv.Sniffer().sniff(txt[:4096],delimiters=';,\t')
                except csv.Error: dialect=csv.excel
                reader=csv.DictReader(io.StringIO(txt),dialect=dialect)
                aliases={'titel':'title','spiel':'title','konsole':'platform','system':'platform','status':'status','region':'region','zustand':'condition','umfang':'completeness','edition':'edition','preis':'price','kaufdatum':'date','bewertung':'rating','notizen':'notes','cover_url':'cover','cover':'cover','spielfortschritt':'play_status','spielstatus':'play_status'}
                seen=set(); records=[]; statuses={'besitze ich':'owned','besitz':'owned','in sammlung':'owned','vorhanden':'owned','wunschliste':'wanted','gesucht':'wanted','bestellt':'ordered','verkauft':'sold'}
                with db() as con:
                    for entry in status_rows(con):statuses[effective_status_label(entry['id'],entry['label']).casefold()]=entry['id']
                if not reader.fieldnames or not {'title','platform'} <= {aliases.get(k.strip().lower(),k.strip().lower()) for k in reader.fieldnames if k}: raise BadRequest('CSV benötigt mindestens title und platform (oder Titel und Konsole).')
                for i,row in enumerate(reader,2):
                    if i>MAX_RECORDS+1: raise BadRequest('CSV enthält zu viele Einträge.')
                    r={aliases.get(k.strip().lower(),k.strip().lower()):v or '' for k,v in row.items() if k}
                    for k,v in r.items():
                        if v.startswith("'") and v[1:].lstrip().startswith(('=','+','-','@')): r[k]=v[1:]
                    if not any(r.values()): continue
                    r['status']=statuses.get(r.get('status','').strip().casefold(),r.get('status','').strip().casefold() or 'owned')
                    try: records.append(clean(r))
                    except BadRequest as e: raise BadRequest(f'CSV-Zeile {i}: {e}')
                with db() as con:
                    for r in con.execute('SELECT title,platform,region,edition FROM games'): seen.add(tuple(str(r[k]).casefold() for k in ('title','platform','region','edition')))
                    added=0
                    for r in records:
                        key=tuple(r[k].casefold() for k in ('title','platform','region','edition'))
                        if key in seen: continue
                        insert(con,r); seen.add(key); added+=1
                    self.event(con,'csv_imported','',{'count':added,'skipped':len(records)-added})
                return self.json(200,{'count':added,'skipped':len(records)-added})
            if path=='/api/demo' and method=='POST':
                with db() as con:
                    if con.execute('SELECT COUNT(*) FROM games').fetchone()[0]: raise BadRequest('Beispieldaten können nur in einer leeren Sammlung geladen werden.')
                    allowed={r['id'] for r in status_rows(con)}
                    for title,platform,status,region,completeness,name in DEMO:
                        if status not in allowed:status='owned'
                        insert(con,clean({'title':title,'platform':platform,'status':status,'region':region,'completeness':completeness,'cover':boxart_base(platform)+quote(name+'.png',safe=''),'notes':'Beispieleintrag – du kannst diesen Eintrag bearbeiten oder löschen.'}))
                    self.event(con,'demo_loaded','',{'count':len(DEMO)})
                return self.json(200,{'count':len(DEMO)})
            raise NotFound()
        except igdb.IGDBError as e: self.json(e.status,{'error':str(e)})
        except BadRequest as e: self.json(400,{'error':str(e)})
        except Forbidden: self.json(403,{'error':'Keine Berechtigung.'})
        except NotFound: self.json(404,{'error':'Nicht gefunden.'})
        except (BrokenPipeError,ConnectionResetError): pass
        except Exception as e:
            import traceback; traceback.print_exc(); self.json(500,{'error':'Interner Fehler. Bitte Server-Log prüfen.'})

if __name__=='__main__':
    init(); print(f'PixelArchive: Datenspeicher {DATA}',flush=True)
    with db() as con:
        if not con.execute('SELECT 1 FROM users LIMIT 1').fetchone():print('Ersteinrichtung erforderlich: APP_USER und APP_PASSWORD in der Container-Konfiguration setzen, dann Container neu starten.',flush=True)
    if os.environ.get('TLS_ENABLED','0')=='1':
        from tls_server import serve_https
        serve_https(Handler,DATA)
    else:
        print(f'PixelArchive HTTP: Port {PORT}',flush=True)
        ThreadingHTTPServer(('0.0.0.0',PORT),Handler).serve_forever()
