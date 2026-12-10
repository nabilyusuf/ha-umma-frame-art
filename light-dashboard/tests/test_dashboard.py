import datetime as dt
import http.client
import importlib.util
import json
import pathlib
import threading
import time
import unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('dashboard',pathlib.Path(__file__).resolve().parents[1]/'server.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def state(value,**attrs):return {'state':value,'available':True,'stale':False,'attributes':attrs,'updated':dt.datetime.now(dt.timezone.utc).isoformat()}
def states():return {'door':state('locked'), 'port':state('closed',supported_features=3), 'cable':state('locked'), 'ac':state('cool',hvac_modes=['off','cool'])}

class PrayerTests(unittest.TestCase):
 def setUp(self):
  self.date=dt.date(2026,12,6)
  self.annual={'days':{'2026-12-06':dict(zip(m.NAMES,['03:59','13:15','17:04','20:34','22:04'])),'2026-12-07':dict(zip(m.NAMES,['03:59','13:15','17:05','20:35','22:05']))}}
  self.iq={'iqamahFixed':{'Fajr':'06:15'},'iqamahOffsets':{'Dhuhr':10,'Asr':10,'Maghrib':3,'Isha':10},'iqamahSchedule':{'Fajr':[{'from':'2026-11-10','time':'05:00'}]},'jummah':[{'time':'13:00'},{'time':'14:10'}]}
 def test_official_rules_dated_fixed_offsets(self):
  rows=m.prayer_rows(self.date,self.annual,self.iq)
  self.assertEqual([x['iqamah'] for x in rows],['05:00','13:25','17:14','20:37','22:14'])
 def test_no_invented_iqamah(self):
  self.assertTrue(all(x['iqamah'] is None for x in m.prayer_rows(self.date,self.annual,{})))
 def test_friday(self):
  date=dt.date(2026,12,11);self.annual['days'][date.isoformat()]=self.annual['days']['2026-12-06']
  self.assertEqual(m.prayer_rows(date,self.annual,self.iq)[1]['iqamah'],'13:00')
 def test_missing_date(self):self.assertTrue(all(x['athan'] is None for x in m.prayer_rows(dt.date(2028,1,1),self.annual,self.iq)))
 def test_next_day_and_stale(self):
  with patch.object(m.ANNUAL,'get',return_value=self.annual),patch.object(m.IQAMAH,'get',return_value=self.iq):
   p=m.prayers(dt.datetime(2026,12,6,23,30,tzinfo=m.TZ));self.assertEqual(p['next']['name'],'Fajr');self.assertTrue(p['next']['tomorrow']);self.assertTrue(p['stale'])
 def test_dst(self):self.assertEqual(m.stamp(dt.date(2026,10,4),'06:00').utcoffset(),dt.timedelta(hours=11))

class RecoveryTests(unittest.TestCase):
 def test_feed_outage_then_recovery(self):
  feed=m.Feed('https://example.invalid/feed',3600)
  with patch.object(m,'request',return_value={'days':{'a':1}}):feed.refresh()
  feed.attempt=0
  with patch.object(m,'request',side_effect=TimeoutError()):feed.refresh()
  self.assertTrue(feed.failed);self.assertEqual(feed.get(),{'days':{'a':1}})
  feed.attempt=0
  with patch.object(m,'request',return_value={'days':{'b':2}}):feed.refresh()
  self.assertFalse(feed.failed);self.assertEqual(feed.get(),{'days':{'b':2}})
 def test_server_refreshes_token_without_exposing_it(self):
  s={'lock':threading.RLock(),'expires':0,'refresh_token':'private-refresh'}
  with patch.object(m,'request',side_effect=[{'access_token':'private-access','expires_in':1800},{'ok':True}]) as r:
   self.assertEqual(m.ha(s,'states'),{'ok':True})
   self.assertEqual(r.call_count,2);self.assertEqual(r.call_args.args[-1],'private-access')

class StateTests(unittest.TestCase):
 def test_unchanged_lock_is_fresh_when_reported_again(self):
  old='2026-01-01T00:00:00+00:00';fresh=dt.datetime.now(dt.timezone.utc).isoformat()
  rest=[{'entity_id':m.ENT['door'],'state':'locked','last_updated':old}]
  native=[dict(rest[0],last_reported=fresh)]
  merged=m.report_times(rest,native)
  self.assertTrue(m.normalized(merged[0],1200)['available'])
  self.assertNotIn('last_reported',rest[0])
 def test_report_enrichment_does_not_broaden_access_or_hide_changes(self):
  old='2026-01-01T00:00:00+00:00';fresh=dt.datetime.now(dt.timezone.utc).isoformat()
  rest=[{'entity_id':m.ENT['door'],'state':'locked','last_updated':old}]
  native=[{'entity_id':m.ENT['door'],'state':'unlocked','last_updated':fresh,'last_reported':fresh},{'entity_id':m.ENT['ac'],'state':'cool','last_reported':fresh}]
  out=m.report_times(rest,native);self.assertEqual(out,rest)
  self.assertFalse(m.normalized(out[0],1200)['available'])
 def test_vehicle_cadence_margin_and_actual_outage(self):
  ago=lambda n:(dt.datetime.now(dt.timezone.utc)-dt.timedelta(seconds=n)).isoformat()
  self.assertTrue(m.normalized({'state':'locked','last_reported':ago(660)},1200)['available'])
  self.assertFalse(m.normalized({'state':'locked','last_reported':ago(1300)},1200)['available'])
  self.assertFalse(m.normalized({'state':'unavailable','last_reported':ago(1)},1200)['available'])

 def test_unavailable_and_old(self):
  self.assertFalse(m.normalized({'state':'unknown'})['available'])
  self.assertFalse(m.normalized({'state':'locked','last_updated':'2020-01-01T00:00:00+00:00'})['available'])
 def test_features_and_stale(self):
  x=states();self.assertIn('open_port',[a['id'] for a in m.actions(x)])
  x['port']['attributes']['supported_features']=0;self.assertNotIn('open_port',[a['id'] for a in m.actions(x)])
  x['door']['available']=False;self.assertNotIn('unlock',[a['id'] for a in m.actions(x)])
 def test_cable_and_ac(self):
  x=states();x['port']['state']='open';self.assertIn('unlock_cable',[a['id'] for a in m.actions(x)]);self.assertIn('ac_off',[a['id'] for a in m.actions(x)])

class SecurityTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Handler);threading.Thread(target=cls.server.serve_forever,daemon=True).start()
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
 def setUp(self):
  m.SESSIONS.clear();m.PAIRS.clear();m.ATTEMPTS.clear()
  self.s={'until':time.time()+3600,'csrf':'csrf-test','lock':threading.RLock(),'commands':{},'intents':{}}
  m.SESSIONS['test']=self.s
  self.spy=patch.object(m,'ha');self.ha=self.spy.start();self.addCleanup(self.spy.stop)
  self.snap=patch.object(m,'snapshot',return_value=states());self.snap.start();self.addCleanup(self.snap.stop)
 def post(self,path,body,auth=True,origin=m.BASE,csrf='csrf-test',host=None):
  c=http.client.HTTPConnection('127.0.0.1',self.server.server_port)
  headers={'Host':host or m.BASE.split('//')[1],'Origin':origin,'X-CSRF-Token':csrf,'Content-Type':'application/json'}
  if auth:headers['Cookie']='light_session=test'
  c.request('POST',path,json.dumps(body),headers);r=c.getresponse();out=(r.status,json.loads(r.read()));c.close();return out
 def test_read_only_data_has_no_control_access(self):
  self.snap.stop()
  raw=[]
  for key,entity in m.ENT.items():
   raw.append({'entity_id':entity,'state':'locked' if key=='door' else 'unknown','attributes':{},'last_reported':dt.datetime.now(dt.timezone.utc).isoformat()})
  m.PUBLIC_CACHE.pop('fetched',None)
  with patch.object(m,'STATE_READER',return_value=raw),patch.object(m,'FORECAST_READER',return_value={'service_response':{}}),patch.object(m,'prayers',return_value={}):
   c=http.client.HTTPConnection('127.0.0.1',self.server.server_port);c.request('GET','/api/data',headers={'Host':m.BASE.split('//')[1]});r=c.getresponse();d=json.loads(r.read());c.close()
   self.assertEqual(r.status,200);self.assertFalse(d['authenticated']);self.assertEqual(d['actions'],[]);self.assertEqual(d['states']['door']['state'],'locked');self.assertEqual(d['csrf'],'')
  self.assertEqual(self.post('/api/prepare',{'action':'unlock'},auth=False)[0],401);self.ha.assert_not_called()
 def test_oauth_callback_rejects_unbound_state(self):
  m.FLOWS['state']={'nonce':'nonce','until':time.time()+60,'verifier':'private'}
  c=http.client.HTTPConnection('127.0.0.1',self.server.server_port)
  c.request('GET','/callback?state=state&code=unused',headers={'Host':m.BASE.split('//')[1]})
  r=c.getresponse();self.assertEqual(r.status,403);r.read();c.close();self.ha.assert_not_called()
 def test_oauth_tokens_stay_on_server(self):
  m.FLOWS['state']={'nonce':'nonce','until':time.time()+60,'verifier':'private'}
  c=http.client.HTTPConnection('127.0.0.1',self.server.server_port)
  with patch.object(m,'request',return_value={'access_token':'SECRET_ACCESS','refresh_token':'SECRET_REFRESH','expires_in':1800}):
   c.request('GET','/callback?state=state&code=unused',headers={'Host':m.BASE.split('//')[1],'Cookie':'light_login=nonce'})
   r=c.getresponse();self.assertEqual(r.status,302);body=r.read();headers=str(r.getheaders())
   self.assertNotIn('SECRET',headers);self.assertNotIn(b'SECRET',body);self.assertIn('HttpOnly',headers)
  c.close();self.assertTrue(any(x.get('access_token')=='SECRET_ACCESS' for x in m.SESSIONS.values()))
 def test_no_auth(self):self.assertEqual(self.post('/api/execute',{},auth=False)[0],401);self.ha.assert_not_called()
 def test_csrf_origin_and_host(self):
  self.assertEqual(self.post('/api/prepare',{'action':'unlock'},csrf='')[0],403)
  self.assertEqual(self.post('/api/prepare',{'action':'unlock'},origin='http://evil.example')[0],403)
  self.assertEqual(self.post('/api/prepare',{},host='evil.example')[0],403);self.ha.assert_not_called()
 def test_confirmation_and_replay(self):
  status,d=self.post('/api/prepare',{'action':'unlock'});self.assertEqual(status,200);self.assertTrue(d['confirmation'])
  self.assertEqual(self.post('/api/execute',{'nonce':d['nonce'],'confirmed':False})[0],403)
  self.assertEqual(self.post('/api/execute',{'nonce':d['nonce'],'confirmed':True})[0],409);self.ha.assert_not_called()
 def test_expired_and_state_changed(self):
  _,d=self.post('/api/prepare',{'action':'open_port'});self.s['intents'][d['nonce']]['until']=0
  self.assertEqual(self.post('/api/execute',{'nonce':d['nonce'],'confirmed':True})[0],409)
  _,d=self.post('/api/prepare',{'action':'unlock'})
  with patch.object(m,'snapshot',return_value={}):self.assertEqual(self.post('/api/execute',{'nonce':d['nonce'],'confirmed':True})[0],409)
  self.ha.assert_not_called()
 def test_allowlist(self):self.assertEqual(self.post('/api/prepare',{'action':'honk_horn'})[0],409);self.ha.assert_not_called()
 def test_pair_one_use(self):
  _,d=self.post('/api/pair-code',{});code=d['code'];self.assertNotIn('access_token',d)
  self.assertEqual(self.post('/api/pair',{'code':code},auth=False)[0],200)
  self.assertEqual(self.post('/api/pair',{'code':code},auth=False)[0],403)
 def test_pair_rate_limit(self):
  for _ in range(5):self.assertEqual(self.post('/api/pair',{'code':'wrong'},auth=False)[0],403)
  self.assertEqual(self.post('/api/pair',{'code':'wrong'},auth=False)[0],429)
 def test_dispatch_mocked_and_no_retry(self):
  self.s['commands']['c']={'key':'door','at':time.time()-1,'status':'pending'}
  a=next(x for x in m.actions(states()) if x['id']=='unlock')
  x=states();x['door']=state('unlocked')
  with patch.object(m,'snapshot',return_value=x),patch.object(m.time,'sleep'):
   m.command(self.s,'c',a)
  self.assertEqual(self.s['commands']['c']['status'],'success');self.ha.assert_called_once()
 def test_delivery_failure_is_not_success(self):
  self.s['commands']['c']={'key':'door','at':time.time(),'status':'pending'};self.ha.side_effect=TimeoutError()
  a=next(x for x in m.actions(states()) if x['id']=='unlock');m.command(self.s,'c',a)
  self.assertEqual(self.s['commands']['c']['status'],'failed');self.ha.assert_called_once()

if __name__=='__main__':unittest.main()
