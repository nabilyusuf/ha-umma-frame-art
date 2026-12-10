#!/usr/bin/env python3
"""Light Dashboard: stdlib-only LAN service. No physical commands at startup."""
import base64, datetime as dt, hashlib, http.cookies, ipaddress, json, math, os, pathlib, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parent
TZ=ZoneInfo('Australia/Melbourne')
CONFIG=json.loads((ROOT/'config.json').read_text())
HA=CONFIG['ha_url'].rstrip('/')
BASE=CONFIG['base_url'].rstrip('/')
CLIENT=BASE+'/'
NAMES=['Fajr','Dhuhr','Asr','Maghrib','Isha']
ENT=CONFIG['entities']
OPENER=build_opener(ProxyHandler({}))
STATE_READER=None
FORECAST_READER=None
PUBLIC_CACHE={'lock':threading.RLock(),'read_only':True,'csrf':'','commands':{}}
SESSIONS={}; FLOWS={}; PAIRS={}; ATTEMPTS={}; LOCK=threading.RLock()

def request(url, data=None, token=None, form=False, timeout=12):
    headers={'Accept':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    if data is not None:
        headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
        data=(urlencode(data) if form else json.dumps(data)).encode()
    with OPENER.open(Request(url,data=data,headers=headers),timeout=timeout) as r:
        raw=r.read(2_000_000)
        return json.loads(raw) if raw else {}

def ha(session,path,data=None):
    with session['lock']:
        if time.time()>session['expires']-60:
            t=request(HA+'/auth/token',{'grant_type':'refresh_token','refresh_token':session['refresh_token'],'client_id':CLIENT},form=True)
            session.update(access_token=t['access_token'],expires=time.time()+t['expires_in'])
        return request(HA+'/api/'+path,data,session['access_token'])

class Feed:
    def __init__(self,url,interval): self.url=url; self.interval=interval; self.data={}; self.at=0; self.attempt=0; self.failed=False
    def get(self):
        return self.data
    def refresh(self):
        if time.time()-self.attempt> (60 if self.failed else self.interval):
            self.attempt=time.time()
            try:
                d=request(self.url,timeout=5)
                if not isinstance(d,dict): raise ValueError('Invalid feed')
                self.data=d; self.at=time.time(); self.failed=False
            except Exception: self.failed=True
        return self.data
ANNUAL=Feed(CONFIG['timetable_url'],21600)
IQAMAH=Feed(CONFIG['iqamah_url'],3600)

def stamp(date,hhmm):
    t=dt.time.fromisoformat(hhmm)
    return dt.datetime.combine(date,t,TZ)

def prayer_rows(date,annual,iq):
    row=annual.get('days',{}).get(date.isoformat(),{})
    out=[]
    for name in NAMES:
        a=row.get(name); i=None
        if a:
            stamp(date,a) # Reject malformed feed
            fixed=iq.get('iqamahFixed',{}).get(name)
            scheduled=[x for x in iq.get('iqamahSchedule',{}).get(name,[]) if x.get('from','9999')<=date.isoformat() and (not x.get('until') or date.isoformat()<=x['until'])]
            if name=='Dhuhr' and date.weekday()==4:
                i=(iq.get('jummah') or [{}])[0].get('time')
            elif scheduled: i=sorted(scheduled,key=lambda x:x['from'])[-1].get('time')
            elif fixed: i=fixed
            elif name in iq.get('iqamahOffsets',{}):
                i=(stamp(date,a)+dt.timedelta(minutes=int(iq['iqamahOffsets'][name]))).strftime('%H:%M')
            if i: stamp(date,i)
        out.append({'name':name,'athan':a,'iqamah':i,'athan_epoch':stamp(date,a).timestamp() if a else None,'iqamah_epoch':stamp(date,i).timestamp() if i else None})
    return out

def prayers(now=None):
    now=now or dt.datetime.now(TZ)
    with LOCK:
        annual=ANNUAL.get(); iq=IQAMAH.get()
        source='UMMA published timetable'; manual=False
        path=ROOT/'manual-prayers.json'
        if path.exists():
            m=json.loads(path.read_text()); today=m.get('days',{}).get(now.date().isoformat())
            if today:
                rows=[{'name':n,'athan':today[n]['athan'],'iqamah':today[n]['iqamah'],'athan_epoch':stamp(now.date(),today[n]['athan']).timestamp(),'iqamah_epoch':stamp(now.date(),today[n]['iqamah']).timestamp()} for n in NAMES]
                source='Manual • '+m.get('source','verify with UMMA'); manual=True
            else: rows=prayer_rows(now.date(),annual,iq)
        else: rows=prayer_rows(now.date(),annual,iq)
        nxt=None
        for r in rows:
            if r['athan_epoch'] and r['athan_epoch']>now.timestamp(): nxt={'name':r['name'],'at':r['athan_epoch'],'tomorrow':False}; break
        if not nxt:
            tomorrow=prayer_rows(now.date()+dt.timedelta(days=1),annual,iq)
            if tomorrow[0]['athan_epoch']: nxt={'name':'Fajr','at':tomorrow[0]['athan_epoch'],'tomorrow':True}
        stale=not manual and (ANNUAL.failed or IQAMAH.failed or time.time()-ANNUAL.at>43200 or time.time()-IQAMAH.at>7200)
        return {'rows':rows,'next':nxt,'date':now.date().isoformat(),'source':source,'stale':stale,'checked':min(ANNUAL.at,IQAMAH.at),'jummah':iq.get('jummah',[]) if now.weekday()==4 else [],'coverage':annual.get('source',{}).get('lastDate')}

def normalized(x,age=180):
    x=x or {}; state=x.get('state','unavailable'); at=x.get('last_reported') or x.get('last_updated'); old=True
    try: old=time.time()-dt.datetime.fromisoformat(at).timestamp()>age
    except (ValueError,TypeError): pass
    return {'state':state,'attributes':x.get('attributes',{}),'updated':at,'stale':old,'available':state not in ('unknown','unavailable') and not old}

def report_times(states,native):
    """Enrich only already-authorised, matching states; never broaden entity visibility."""
    reports={x['entity_id']:x for x in native}
    result=[]
    for state in states:
        item=dict(state); live=reports.get(item['entity_id'],{})
        if (live.get('state')==item.get('state') and
                live.get('last_updated')==item.get('last_updated') and live.get('last_reported')):
            item['last_reported']=live['last_reported']
        result.append(item)
    return result

def snapshot(s,force=False):
    with s['lock']:
        if force or time.time()-s.get('fetched',0)>10:
            states=STATE_READER() if s.get('read_only') else ha(s,'states')
            if not s.get('read_only') and STATE_READER:
                states=report_times(states,STATE_READER())
            mapping={x['entity_id']:x for x in states}
            s['states']={k:normalized(mapping.get(v),CONFIG.get('max_age',{}).get(k,180)) for k,v in ENT.items()}
            s['fetched']=time.time()
        return s['states']

def actions(states):
    result=[]
    def add(name,key,domain,service,target,feature=None):
        x=states.get(key,{})
        if x.get('available') and (feature is None or int(x.get('attributes',{}).get('supported_features',0)) & feature):
            result.append({'id':name,'key':key,'domain':domain,'service':service,'entity':ENT[key],'target':target})
    lock=states.get('door',{}).get('state')
    if lock=='locked': add('unlock','door','lock','unlock','unlocked')
    elif lock=='unlocked': add('lock','door','lock','lock','locked')
    port=states.get('port',{}).get('state'); cable=states.get('cable',{}).get('state')
    if port=='closed': add('open_port','port','cover','open_cover','open',1)
    elif port=='open' and cable=='locked': add('unlock_cable','cable','lock','unlock','unlocked')
    ac=states.get('ac',{}); mode=ac.get('state'); modes=ac.get('attributes',{}).get('hvac_modes',[])
    if mode=='off' and CONFIG['ac_on_mode'] in modes: add('ac_on','ac','climate','set_hvac_mode',CONFIG['ac_on_mode'])
    elif mode in modes and mode!='off' and 'off' in modes: add('ac_off','ac','climate','set_hvac_mode','off')
    return result

class Handler(BaseHTTPRequestHandler):
    server_version='LightDashboard'
    def log_message(self,*args): pass # Do not log OAuth authorization codes or cookies.
    def respond(self,status,body,kind='application/json',headers=None):
        if kind=='application/json': body=json.dumps(body).encode()
        elif isinstance(body,str): body=body.encode()
        self.send_response(status)
        for k,v in {'Content-Type':kind,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}.items():self.send_header(k,v)
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def cookie(self,name):
        try: return http.cookies.SimpleCookie(self.headers.get('Cookie',''))[name].value
        except (KeyError,http.cookies.CookieError):return ''
    def setcookie(self,name,value,age):
        return name+'='+value+'; Path=/; HttpOnly; SameSite=Lax; Max-Age='+str(age)+ ('; Secure' if BASE.startswith('https:') else '')
    def session(self):
        with LOCK:
            sid=self.cookie('light_session'); s=SESSIONS.get(sid)
            if s and time.time()<s['until']: return s
            SESSIONS.pop(sid,None)
        return None
    def guarded(self):
        host=urlsplit(BASE).netloc
        if self.headers.get('Host')!=host or not ipaddress.ip_address(self.client_address[0]).is_private:
            self.respond(403,{'error':'Local access only'}); return False
        return True
    def do_GET(self):
        if not self.guarded():return
        p=urlsplit(self.path); q=parse_qs(p.query)
        try:
            if p.path=='/login':
                state=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(48); nonce=secrets.token_urlsafe(32)
                with LOCK:
                    for k in list(FLOWS):
                        if FLOWS[k]['until']<time.time():FLOWS.pop(k)
                    FLOWS[state]={'until':time.time()+300,'nonce':nonce,'verifier':verifier}
                challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
                self.respond(302,b'', 'text/plain',{'Location':HA+'/auth/authorize?'+urlencode({'client_id':CLIENT,'redirect_uri':BASE+'/callback','state':state,'code_challenge':challenge,'code_challenge_method':'S256'}),'Set-Cookie':self.setcookie('light_login',nonce,300)})
            elif p.path=='/callback':
                with LOCK:f=FLOWS.pop(q.get('state',[''])[0],None)
                if not f or time.time()>f['until'] or not secrets.compare_digest(f['nonce'],self.cookie('light_login')):return self.respond(403,{'error':'Sign-in expired. Start again.'})
                t=request(HA+'/auth/token',{'grant_type':'authorization_code','code':q.get('code',[''])[0],'client_id':CLIENT,'code_verifier':f['verifier']},form=True)
                sid=secrets.token_urlsafe(48)
                with LOCK:
                    SESSIONS[sid]={'access_token':t['access_token'],'refresh_token':t['refresh_token'],'expires':time.time()+t['expires_in'],'until':time.time()+86400*30,'csrf':secrets.token_urlsafe(32),'lock':threading.RLock(),'commands':{},'intents':{}}
                self.respond(302,b'','text/plain',{'Location':'/','Set-Cookie':self.setcookie('light_session',sid,86400*30)})
            elif p.path=='/api/data':
                s=self.session(); authenticated=bool(s)
                if not s and STATE_READER:s=PUBLIC_CACHE
                data={'now':time.time(),'melbourne_offset':dt.datetime.now(TZ).utcoffset().total_seconds(),'display_date':dt.datetime.now(TZ).strftime('%A, %d %B'),'prayers':prayers(),'authenticated':authenticated}
                if s:
                    try:
                        states=snapshot(s); choices=actions(states) if authenticated else []
                        data.update(states=states,actions=[{'id':a['id'],'key':a['key']} for a in choices],csrf=s['csrf'],fetched=s['fetched'])
                        if time.time()-s.get('forecast_at',0)>1800:
                            try:
                                fc=FORECAST_READER() if s.get('read_only') else ha(s,'services/weather/get_forecasts?return_response',{'entity_id':ENT['weather'],'type':'daily'})
                                s['forecast']=fc.get('service_response',{}).get(ENT['weather'],{}).get('forecast',[]);s['forecast_at']=time.time()
                            except Exception:s['forecast_error']=True
                        today=dt.datetime.now(TZ).date().isoformat()
                        data['forecast']=next((x for x in s.get('forecast',[]) if dt.datetime.fromisoformat(x['datetime'].replace('Z','+00:00')).astimezone(TZ).date().isoformat()==today),None)
                        data['forecast_stale']=time.time()-s.get('forecast_at',0)>3600
                        data['commands']=s['commands']
                    except HTTPError as e:
                        data['error']='Sign in again' if e.code in (400,401,403) else 'Home Assistant unavailable';data['actions']=[]
                    except Exception:data['error']='Home Assistant unavailable';data['actions']=[]
                self.respond(200,data)
            elif p.path=='/health':self.respond(200,{'status':'ok','controls':'authenticated only'})
            elif p.path in ('/','/app.js','/style.css','/icon.svg','/apple-touch-icon.png'):
                name={'/':'index.html'}.get(p.path,p.path[1:]); mime={'html':'text/html; charset=utf-8','js':'application/javascript','css':'text/css','svg':'image/svg+xml','png':'image/png'}[name.rsplit('.',1)[1]]
                self.respond(200,(ROOT/'static'/name).read_bytes(),mime)
            else:self.respond(404,{'error':'Not found'})
        except Exception:self.respond(502,{'error':'Data unavailable; retry shortly'})
    def do_POST(self):
        if not self.guarded():return
        if urlsplit(self.path).path=='/api/pair':
            if self.headers.get('Origin')!=BASE:return self.respond(403,{'error':'Invalid origin'})
            ip=self.client_address[0]; now=time.time()
            with LOCK:
                tries=[t for t in ATTEMPTS.get(ip,[]) if now-t<300]
                if len(tries)>=5:return self.respond(429,{'error':'Too many attempts. Wait five minutes.'})
                ATTEMPTS[ip]=tries+[now]
                try:
                    size=int(self.headers.get('Content-Length','0'))
                    if size>512:raise ValueError()
                    code=json.loads(self.rfile.read(size)).get('code','')
                    pair=PAIRS.pop(hashlib.sha256(code.encode()).hexdigest(),None)
                    if not pair or now>pair['until']:raise ValueError()
                    source=SESSIONS.get(pair['sid'])
                    if not source or now>source['until']:raise ValueError()
                    sid=secrets.token_urlsafe(48)
                    # Paired browsers share one server-side HA identity and command lock.
                    SESSIONS[sid]=source
                    ATTEMPTS.pop(ip,None)
                    return self.respond(200,{'ok':True},headers={'Set-Cookie':self.setcookie('light_session',sid,86400*30)})
                except Exception:return self.respond(403,{'error':'Invalid or expired pairing code'})
        s=self.session()
        if not s:return self.respond(401,{'error':'Sign in required'})
        if self.headers.get('Origin')!=BASE or not secrets.compare_digest(self.headers.get('X-CSRF-Token',''),s['csrf']):return self.respond(403,{'error':'Invalid request origin'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if size>2048:return self.respond(413,{'error':'Too large'})
            d=json.loads(self.rfile.read(size)); path=urlsplit(self.path).path
            if path=='/api/pair-code':
                code=secrets.token_urlsafe(9)
                with LOCK:
                    for k in list(PAIRS):
                        if PAIRS[k]['until']<time.time():PAIRS.pop(k)
                    PAIRS[hashlib.sha256(code.encode()).hexdigest()]={'sid':self.cookie('light_session'),'until':time.time()+300}
                return self.respond(200,{'code':code})
            if path=='/api/logout':
                try:request(HA+'/auth/revoke',{'token':s['refresh_token']},form=True)
                finally:
                    with LOCK:
                        for sid in list(SESSIONS):
                            if SESSIONS[sid] is s:SESSIONS.pop(sid)
                return self.respond(200,{'ok':True},headers={'Set-Cookie':self.setcookie('light_session','',0)})
            if path=='/api/prepare':
                with s['lock']:
                    if any(c['status']=='pending' for c in s['commands'].values()):return self.respond(409,{'error':'A command is already pending'})
                    a=next((a for a in actions(snapshot(s,True)) if a['id']==d.get('action')),None)
                    if not a:return self.respond(409,{'error':'State unavailable or action unsupported'})
                    nonce=secrets.token_urlsafe(32);s['intents']={nonce:{'action':a,'until':time.time()+30}}
                return self.respond(200,{'nonce':nonce,'action':a['id'],'confirmation':a['id'] in ('unlock','open_port','unlock_cable')})
            if path=='/api/execute':
                with s['lock']:
                    intent=s['intents'].pop(d.get('nonce',''),None)
                    if not intent or time.time()>intent['until']:return self.respond(409,{'error':'Confirmation expired'})
                    a=intent['action']
                    if a['id'] in ('unlock','open_port','unlock_cable') and d.get('confirmed') is not True:return self.respond(403,{'error':'Confirmation required'})
                    choices=actions(snapshot(s,True))
                    if not any(x==a for x in choices):return self.respond(409,{'error':'State changed; review again'})
                    if time.time()-s.get('last_command',0)<10:return self.respond(429,{'error':'Wait before another command'})
                    s['last_command']=time.time();cid=secrets.token_urlsafe(16)
                    s['commands'][cid]={'key':a['key'],'action':a['id'],'status':'pending','message':'Sending command','at':time.time()}
                    threading.Thread(target=command,args=(s,cid,a),daemon=True).start()
                return self.respond(202,{'id':cid})
            self.respond(404,{'error':'Not found'})
        except Exception:self.respond(502,{'error':'Request failed; verify device state before retrying'})

def command(s,cid,a):
    c=s['commands'][cid];payload={'entity_id':a['entity']}
    if a['domain']=='climate':payload['hvac_mode']=a['target']
    try:
        ha(s,'services/'+a['domain']+'/'+a['service'],payload)
        c['message']='Accepted • waiting for device'
        deadline=time.time()+45
        while time.time()<deadline:
            time.sleep(3)
            x=snapshot(s,True)[a['key']]
            # Require a state report after command dispatch, not an optimistic response.
            try:reported=dt.datetime.fromisoformat(x['updated']).timestamp()>=c['at']
            except (TypeError,ValueError):reported=False
            if x['available'] and reported and x['state']==a['target']:
                c.update(status='success',message='Confirmed by Home Assistant');return
        c.update(status='unconfirmed',message='No confirmation • check device before retrying')
    except Exception:c.update(status='failed',message='Command failed or delivery unknown • check device')
    finally:
        with s['lock']:
            for old in list(s['commands']):
                if time.time()-s['commands'][old]['at']>3600:s['commands'].pop(old)

def refresh_feed(feed):
    while True:
        feed.refresh()
        time.sleep(30)

if __name__=='__main__':
    for feed in (ANNUAL,IQAMAH):threading.Thread(target=refresh_feed,args=(feed,),daemon=True).start()
    ThreadingHTTPServer((CONFIG['bind'],CONFIG['port']),Handler).serve_forever()
