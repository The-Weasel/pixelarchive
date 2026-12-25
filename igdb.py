"""Server-side Twitch OAuth / IGDB v4 integration. Only fixed HTTPS API endpoints."""
import json, os, re, threading, time
from collections import OrderedDict
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

CLIENT_ID = os.environ.get('IGDB_CLIENT_ID', '').strip()
CLIENT_SECRET = os.environ.get('IGDB_CLIENT_SECRET', '').strip()
TOKEN_URL = 'https://id.twitch.tv/oauth2/token'
API_URL = 'https://api.igdb.com/v4/games'
PLATFORM_URL = 'https://api.igdb.com/v4/platforms'
PLATFORM_BASIC_FIELDS = 'name,abbreviation,alternative_name,generation,platform_family.name,platform_type.name,platform_logo.image_id,summary,url'
PLATFORM_FIELDS = PLATFORM_BASIC_FIELDS+',versions.main_manufacturer.company.name,versions.platform_version_release_dates.date'
IMAGE_BASE = 'https://images.igdb.com/igdb/image/upload/'
# IGDB platform IDs for the standard PixelArchive platforms. Other systems are still
# searchable unfiltered and may be added with their IGDB platform name.
PLATFORM_IDS = {'NES':18,'SNES':19,'Nintendo 64':4,'Game Boy':33,'Game Boy Color':22,
 'Game Boy Advance':24,'GameCube':21,'Nintendo DS':20,'Nintendo 3DS':37,'Wii':5,'Wii U':41,
 'Switch':130,'Master System':64,'Mega Drive':29,'Game Gear':35,'Saturn':32,'Dreamcast':23,
 'PlayStation':7,'PlayStation 2':8,'PlayStation 3':9,'PlayStation 4':48,'PlayStation 5':167,
 'PSP':38,'PS Vita':46,'Xbox':11,'Xbox 360':12,'Xbox One':49,'Xbox Series':169,
 'Atari 2600':59,'Neo Geo':80,'PC Engine':86,'Commodore 64':15,'Amiga':16,'PC':6}
PLATFORM_LABELS = {v:k for k,v in PLATFORM_IDS.items()}
FIELDS = ('name,cover.image_id,platforms.name,platforms.abbreviation,first_release_date,'
          'release_dates.date,release_dates.platform,genres.name,themes.name,game_modes.name,'
          'involved_companies.company.name,involved_companies.developer,involved_companies.publisher,'
          'summary,total_rating,total_rating_count,rating,rating_count,franchises.name,version_title,url')

class IGDBError(Exception):
    def __init__(self,message,status=502): super().__init__(message); self.status=status

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

OPENER=build_opener(NoRedirect())
LOCK=threading.Lock()
TOKEN=''; TOKEN_EXPIRY=0; LAST_REQUEST=0
CACHE=OrderedDict()

def configured(): return bool(CLIENT_ID and CLIENT_SECRET)

def read_json(req,limit=8*1024*1024):
    with OPENER.open(req,timeout=12) as res:
        raw=res.read(limit+1)
    if len(raw)>limit: raise IGDBError('IGDB-Antwort zu groß.')
    return json.loads(raw)

def token(force=False):
    global TOKEN,TOKEN_EXPIRY
    if not configured(): raise IGDBError('IGDB ist noch nicht eingerichtet. Trage IGDB_CLIENT_ID und IGDB_CLIENT_SECRET in der Container-Konfiguration ein.',503)
    if not force and TOKEN and time.monotonic()<TOKEN_EXPIRY: return TOKEN
    form=urlencode({'client_id':CLIENT_ID,'client_secret':CLIENT_SECRET,'grant_type':'client_credentials'}).encode()
    req=Request(TOKEN_URL,data=form,headers={'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json','User-Agent':'PixelArchive/2.0'},method='POST')
    try:
        result=read_json(req,16384)
        value=result['access_token']; expires=int(result['expires_in'])
        if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9._~+/-]+={0,2}',value) or expires<=0: raise ValueError()
    except HTTPError as e:
        if e.code in (400,401,403): raise IGDBError('Twitch hat die Zugangsdaten abgelehnt. Prüfe Client-ID, Client-Secret und den vertraulichen Client-Typ (Confidential).',503) from None
        raise IGDBError('Twitch-Anmeldung vorübergehend nicht verfügbar.') from None
    except (OSError,ValueError,TypeError,KeyError): raise IGDBError('Twitch-Anmeldung fehlgeschlagen. Prüfe Internetverbindung und Zugangsdaten.') from None
    TOKEN=value; TOKEN_EXPIRY=time.monotonic()+max(1,expires-90)
    return TOKEN

def api_request(query,endpoint=API_URL):
    global LAST_REQUEST,TOKEN,TOKEN_EXPIRY
    # Serializes requests and spaces them out to respect IGDB's 4 requests/sec.
    with LOCK:
        for attempt in range(2):
            access=token(force=bool(attempt))
            delay=.27-(time.monotonic()-LAST_REQUEST)
            if delay>0: time.sleep(delay)
            LAST_REQUEST=time.monotonic()
            req=Request(endpoint,data=query.encode('utf-8'),headers={'Client-ID':CLIENT_ID,'Authorization':'Bearer '+access,'Content-Type':'text/plain; charset=utf-8','Accept':'application/json','User-Agent':'PixelArchive/2.0'},method='POST')
            try:
                rows=read_json(req)
                if not isinstance(rows,list): raise ValueError()
                return rows
            except HTTPError as exc:
                if exc.code==401 and not attempt:
                    TOKEN=''; TOKEN_EXPIRY=0; continue
                if exc.code==429: raise IGDBError('IGDB-Anfragelimit erreicht. Bitte kurz warten und erneut suchen.',429) from None
                if exc.code in (401,403): raise IGDBError('IGDB-Zugriff verweigert. Prüfe die Twitch-Anwendung und Zugangsdaten.',503) from None
                if exc.code==400: raise IGDBError('IGDB konnte die Suchanfrage nicht verarbeiten.') from None
                raise IGDBError('IGDB ist vorübergehend nicht erreichbar.') from None
            except (OSError,ValueError,TypeError): raise IGDBError('IGDB antwortet nicht. Prüfe die Internetverbindung deines Containers.') from None
    raise IGDBError('IGDB-Anmeldung fehlgeschlagen.',503)

def text(value,maxlen=240): return value.strip()[:maxlen] if isinstance(value,str) else ''
def items(value): return value if isinstance(value,list) else []
def posint(value): return value if isinstance(value,int) and not isinstance(value,bool) and 0<value<=2147483647 else None

def names(rows):
    return list(dict.fromkeys(text(r.get('name'),120) for r in items(rows) if isinstance(r,dict) and text(r.get('name'),120)))[:40]

def epoch_date(v):
    if isinstance(v,(int,float)) and not isinstance(v,bool):
        try: return datetime.fromtimestamp(v,timezone.utc).date().isoformat()
        except (ValueError,OverflowError,OSError): pass
    return ''

def date_str(v): return v if isinstance(v,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',v) else ''

def image_url(id):
    return IMAGE_BASE+'t_cover_big_2x/'+id+'.jpg' if isinstance(id,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}',id) else ''

def is_image_url(url):
    return isinstance(url,str) and re.fullmatch(r'https://images\.igdb\.com/igdb/image/upload/t_cover_big(?:_2x)?/[A-Za-z0-9_-]{1,80}\.(?:jpg|png)',url) is not None

def game_url(value):
    return value if isinstance(value,str) and re.fullmatch(r'https://(?:www\.)?igdb\.com/games/[A-Za-z0-9_-]{1,400}',value) else ''

def score(n):
    return round(n,1) if isinstance(n,(int,float)) and not isinstance(n,bool) and 0<=n<=100 else None

def normalize(row):
    if not isinstance(row,dict) or not posint(row.get('id')) or not text(row.get('name')): return None
    platforms=[]; seen=set()
    for p in items(row.get('platforms')):
        if not isinstance(p,dict): continue
        pid=posint(p.get('id')); name=text(p.get('name'),100)
        if not pid or not name or pid in seen: continue
        seen.add(pid); platforms.append({'id':pid,'name':name,'label':PLATFORM_LABELS.get(pid,name)})
    dates={}
    for item in items(row.get('release_dates')):
        if not isinstance(item,dict): continue
        p=item.get('platform'); pid=posint(p.get('id') if isinstance(p,dict) else p); dt=epoch_date(item.get('date'))
        if pid and dt and (str(pid) not in dates or dt<dates[str(pid)]): dates[str(pid)]=dt
    dev=[]; pub=[]
    for ic in items(row.get('involved_companies')):
        if not isinstance(ic,dict) or not isinstance(ic.get('company'),dict): continue
        n=text(ic['company'].get('name'),120)
        if n and ic.get('developer') is True: dev.append(n)
        if n and ic.get('publisher') is True: pub.append(n)
    cover=row.get('cover'); cover=image_url(cover.get('image_id')) if isinstance(cover,dict) else ''
    rating=score(row.get('total_rating')); count=posint(row.get('total_rating_count'))
    if rating is None: rating=score(row.get('rating')); count=posint(row.get('rating_count'))
    return {'id':row['id'],'title':text(row['name']),'cover':cover,'platforms':platforms[:100],
            'release_date':epoch_date(row.get('first_release_date')),'platform_dates':dates,
            'genres':names(row.get('genres')),'themes':names(row.get('themes')),'game_modes':names(row.get('game_modes')),
            'developers':list(dict.fromkeys(dev))[:40],'publishers':list(dict.fromkeys(pub))[:40],
            'franchises':names(row.get('franchises')),'summary':text(row.get('summary'),16000),'rating':rating,'rating_count':count,
            'edition':text(row.get('version_title'),120),'url':game_url(row.get('url'))}

def sanitize_metadata(value):
    """Accept only known bounded fields for imported games, including JSON backup restores."""
    if value in (None, '', {}): return {}
    if not isinstance(value,dict) or not posint(value.get('id')): raise ValueError('Ungültige IGDB-Spieldaten.')
    meta={'id':value['id'],'release_date':date_str(value.get('release_date')),'summary':text(value.get('summary'),16000),
          'rating':score(value.get('rating')),'rating_count':posint(value.get('rating_count')),'url':game_url(value.get('url')),
          'title':text(value.get('title')),'cover':value.get('cover') if is_image_url(value.get('cover')) else '', 'edition':text(value.get('edition'),120)}
    for key in ['genres','themes','game_modes','developers','publishers','franchises']:
        meta[key]=list(dict.fromkeys(text(v,120) for v in items(value.get(key)) if text(v,120)))[:40]
    meta['platforms']=[]; seen=set()
    for p in items(value.get('platforms'))[:100]:
        if not isinstance(p,dict): continue
        pid=posint(p.get('id')); name=text(p.get('name'),100); label=text(p.get('label'),100)
        if pid and name and label and pid not in seen:
            seen.add(pid); meta['platforms'].append({'id':pid,'name':name,'label':PLATFORM_LABELS.get(pid,label)})
    meta['platform_dates']={}
    dates=value.get('platform_dates')
    if isinstance(dates,dict):
        for p in meta['platforms']:
            dt=date_str(dates.get(str(p['id'])))
            if dt: meta['platform_dates'][str(p['id'])]=dt
    return meta

def search(q,platform='',platform_id=None):
    if not configured(): raise IGDBError('IGDB ist noch nicht eingerichtet. Hinterlege die Twitch-API-Zugangsdaten in der .env und starte den Container neu.',503)
    # Strip APICalypse syntax characters (including backslashes and quotes) to prevent query injection.
    q=' '.join(re.sub(r'["\\;\x00-\x1f\x7f]',' ',q[:180]).split())
    if len(q)<2: raise IGDBError('Bitte mindestens zwei Zeichen eingeben.',400)
    pid=posint(platform_id) or PLATFORM_IDS.get(platform)
    key=(q.casefold(),pid)
    with LOCK:
        cached=CACHE.get(key)
        if cached and time.monotonic()-cached[0]<600:
            CACHE.move_to_end(key); return cached[1]
    where=f'where platforms = ({pid});' if pid else ''
    rows=api_request(f'search "{q}"; fields {FIELDS}; {where} limit 30;')
    results=[g for raw in rows if (g:=normalize(raw))]
    result={'results':results,'platform_filtered':bool(pid)}
    with LOCK:
        CACHE[key]=(time.monotonic(),result); CACHE.move_to_end(key)
        while len(CACHE)>100: CACHE.popitem(last=False)
    return result


def logo_url(image_id):
    return IMAGE_BASE+'t_logo_med/'+image_id+'.png' if isinstance(image_id,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}',image_id) else ''

def is_logo_url(url):
    return isinstance(url,str) and re.fullmatch(r'https://images\.igdb\.com/igdb/image/upload/t_logo_med(?:_2x)?/[A-Za-z0-9_-]{1,80}\.(?:jpg|png)',url) is not None

def platform_url(value):
    return value if isinstance(value,str) and re.fullmatch(r'https://(?:www\.)?igdb\.com/platforms/[A-Za-z0-9_-]{1,400}',value) else ''

def normalize_platform(row):
    if not isinstance(row,dict) or not posint(row.get('id')) or not text(row.get('name'),100): return None
    pid=row['id']; name=text(row['name'],100); logo=row.get('platform_logo'); dates=[]; makers=[]
    for version in items(row.get('versions')):
        if not isinstance(version,dict): continue
        manufacturer=version.get('main_manufacturer')
        if isinstance(manufacturer,dict) and isinstance(manufacturer.get('company'),dict):
            maker=text(manufacturer['company'].get('name'),120)
            if maker: makers.append(maker)
        for release in items(version.get('platform_version_release_dates')):
            if isinstance(release,dict) and epoch_date(release.get('date')): dates.append(epoch_date(release['date']))
    family=row.get('platform_family'); kind=row.get('platform_type')
    return {'id':pid,'name':name,'label':PLATFORM_LABELS.get(pid,name),'abbreviation':text(row.get('abbreviation'),40),
     'logo':logo_url(logo.get('image_id')) if isinstance(logo,dict) else '', 'generation':posint(row.get('generation')),
     'family':text(family.get('name'),120) if isinstance(family,dict) else '', 'type':text(kind.get('name'),120) if isinstance(kind,dict) else '',
     'manufacturers':list(dict.fromkeys(makers))[:15], 'release_date':min(dates) if dates else '', 'summary':text(row.get('summary'),16000),'url':platform_url(row.get('url'))}

def sanitize_platform(value):
    if value in (None,'',{}): return {}
    if not isinstance(value,dict) or not posint(value.get('id')): raise ValueError('Ungültige IGDB-Konsolendaten.')
    result={'id':value['id'],'generation':posint(value.get('generation')),'release_date':date_str(value.get('release_date')),'url':platform_url(value.get('url')),'logo':value.get('logo') if is_logo_url(value.get('logo')) else ''}
    for key,cap in [('name',100),('label',100),('abbreviation',40),('family',120),('type',120),('summary',16000)]: result[key]=text(value.get(key),cap)
    result['manufacturers']=list(dict.fromkeys(text(v,120) for v in items(value.get('manufacturers')) if text(v,120)))[:15]
    return result

def platform_rows(query):
    try: return api_request(query.replace('{fields}',PLATFORM_FIELDS),PLATFORM_URL)
    except IGDBError as exc:
        if str(exc)!='IGDB konnte die Suchanfrage nicht verarbeiten.': raise
        return api_request(query.replace('{fields}',PLATFORM_BASIC_FIELDS),PLATFORM_URL)

def platform_search(q):
    q=' '.join(re.sub(r'["\\;\x00-\x1f\x7f]',' ',q[:180]).split())
    if len(q)<2: raise IGDBError('Bitte mindestens zwei Zeichen eingeben.',400)
    key=('platforms',q.casefold())
    with LOCK:
        cached=CACHE.get(key)
        if cached and time.monotonic()-cached[0]<600:return cached[1]
    aliases={**{k.casefold():v for k,v in PLATFORM_IDS.items()},'n64':4,'ps1':7,'ps2':8,'ps3':9,'ps4':48,'ps5':167,'gba':24,'gb':33,'gbc':22,'snes':19,'nes':18}
    if q.casefold() in aliases:
        rows=platform_rows(f'fields {{fields}}; where id = ({aliases[q.casefold()]}); limit 1;')
    else: rows=platform_rows(f'search "{q}"; fields {{fields}}; limit 30;')
    result={'results':[p for row in rows if (p:=normalize_platform(row))]}
    with LOCK:
        CACHE[key]=(time.monotonic(),result)
        while len(CACHE)>100:CACHE.popitem(last=False)
    return result

def platforms_by_ids(ids):
    ids=list(dict.fromkeys(n for n in ids if posint(n)))[:100]
    if not ids:return []
    numbers=','.join(str(n) for n in ids)
    rows=platform_rows(f'fields {{fields}}; where id = ({numbers}); limit {len(ids)};')
    return [p for row in rows if (p:=normalize_platform(row))]
