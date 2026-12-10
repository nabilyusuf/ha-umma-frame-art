(function () {
'use strict';
var data = null, csrf = '', busy = false, lastGood = 0, activeIntent = null, serverOffset = 0, actions = {}, timer, polling = false;
var names = {unlock:'Unlock Model Y doors',lock:'Lock Model Y doors',open_port:'Open Model Y charging port',unlock_cable:'Unlock Model Y charging cable',ac_on:'Turn on main air conditioning (cool)',ac_off:'Turn off main air conditioning'};
function el(id) { return document.getElementById(id); }
function text(id,value) { el(id).textContent = value; }
function show(id,on) { el(id).className = on ? el(id).className.replace(/\bhidden\b/g,'') : el(id).className.replace(/\bhidden\b/g,'') + ' hidden'; }
function req(method,path,body,callback) {
 var x = new XMLHttpRequest(), finished = false; x.open(method,path,true); x.timeout = 18000;
 function complete(ok,d) { if (finished) { return; } finished=true;callback(ok,d); }
 if (body) { x.setRequestHeader('Content-Type','application/json'); x.setRequestHeader('X-CSRF-Token',csrf); }
 x.onreadystatechange = function () { if (x.readyState === 4) { var d; try { d=JSON.parse(x.responseText); } catch(e) { d={error:'Connection interrupted'}; } complete(x.status>=200 && x.status<300,d); } };
 x.ontimeout = function () { complete(false,{error:'Connection timed out; check device before retrying'}); };
 x.send(body ? JSON.stringify(body) : null);
}
function timeLabel(v) { if (!v) { return '—'; } return v; }
function age(v) { if (!v) { return 'not reported'; } var n=Math.max(0,Math.floor((new Date().getTime()-new Date(v).getTime())/60000)); return n<1 ? 'just now' : n+' min ago'; }
function clock() {
 var now=new Date(new Date().getTime()+serverOffset), h=now.getHours(), m=now.getMinutes();
 // Clock and dates are supplied in Melbourne time by the server, independent of iPad timezone.
 if (data) { now=new Date((new Date().getTime()+serverOffset)+data.melbourne_offset*1000); h=now.getUTCHours();m=now.getUTCMinutes(); }
 text('clock',(h%12||12)+':'+(m<10?'0':'')+m+(h<12?' am':' pm'));
 if (data && data.prayers.next) { var n=data.prayers.next, seconds=Math.ceil(n.at-(new Date().getTime()+serverOffset)/1000); text('nextName','Next · '+n.name+(n.tomorrow?' tomorrow':'')); text('countdown',seconds>0 ? Math.floor(seconds/3600)+'h '+Math.floor(seconds%3600/60)+'m' : 'Now'); }
 if (lastGood && new Date().getTime()-lastGood>45000) { text('status','Offline / stale · reconnecting automatically');el('status').className='warning';text('prayerNote','Cached timetable · connection lost');el('prayerNote').className='note warning';disable(); }
}
function disable() { ['door','port','ac'].forEach(function(k){el(k).disabled=true;el(k).className='';text(k+'State','Unavailable / stale');}); }
function render(d) {
 data=d;csrf=d.csrf||'';serverOffset=d.now*1000-new Date().getTime();lastGood=new Date().getTime();actions={};
 text('date',d.display_date);text('prayerDate',d.prayers.date);
 var tbody=el('prayerRows'); while(tbody.firstChild){tbody.removeChild(tbody.firstChild);}
 d.prayers.rows.forEach(function(r){ var tr=document.createElement('tr');tr.className=d.prayers.next && !d.prayers.next.tomorrow && d.prayers.next.name===r.name?'upcoming':''; [r.name,timeLabel(r.athan),timeLabel(r.iqamah)].forEach(function(v){var td=document.createElement('td');td.textContent=v;tr.appendChild(td);});tbody.appendChild(tr); });
 var note=d.prayers.source+(d.prayers.stale?' · STALE / feed unavailable':' · auto updated');
 if(d.prayers.jummah.length){note+=' · Jumuah '+d.prayers.jummah.map(function(x){return timeLabel(x.time);}).join(' & ');}
 text('prayerNote',note);el('prayerNote').className='note'+(d.prayers.stale?' warning':'');
 if(!d.prayers.next){text('nextName','Timetable unavailable');text('countdown','—');}
 show('login',!d.authenticated||!!d.error);show('logout',d.authenticated);
 disable();text('temp','—');text('power','—');text('condition','Sign in for home weather');text('forecast','Min —°   Max —°');text('weatherNote','Home Assistant weather unavailable');text('powerNote','Home load unavailable');
 if(d.states && !d.error){
  var s=d.states,w=s.weather,p=s.load,condition=w.state.replace(/-/g,' '), icons={'sunny':'☀','clear-night':'☾','partlycloudy':'⛅','cloudy':'☁','rainy':'☂','pouring':'☂','lightning':'ϟ','lightning-rainy':'ϟ','snowy':'❄','snowy-rainy':'❄','windy':'≋','windy-variant':'≋','fog':'≋','hail':'❄','exceptional':'!'};
  if(w.available){text('temp',Math.round(w.attributes.temperature)+'°');text('condition',condition);text('weatherIcon',icons[w.state]||'☁');}
  else{text('condition','Weather unavailable / stale');}
  text('weatherNote','Reported '+age(w.updated));
  if(d.forecast && !d.forecast_stale){var f=d.forecast;text('forecast','Min '+(f.templow==null?'—':Math.round(f.templow))+'°   Max '+(f.temperature==null?'—':Math.round(f.temperature))+'°');text('weatherNote','Today · '+(f.condition||condition).replace(/-/g,' '));}
  else{text('forecast','Today’s forecast unavailable');}
  var power=parseFloat(p.state),unit=p.attributes.unit_of_measurement;
  if(p.available && isFinite(power) && (unit==='kW'||unit==='W')){text('power',(power/(unit==='W'?1000:1)).toFixed(2));text('powerNote','Powerwall home load · '+age(p.updated));}
  else{text('powerNote','Home load unavailable / stale');}
  (d.actions||[]).forEach(function(a){actions[a.key]=a.id;if(a.key==='cable'){actions.port=a.id;}});
  ['door','port','ac'].forEach(function(k){var x=s[k],state=x.state, color='';
   if(x.available){ if(k==='door'){color=state==='locked'?'green':state==='unlocked'?'amber':'';} else if(k==='ac'){color=state==='off'?'': 'blue';} else {color=state==='open'?'amber':'';} }
   text(k+'State',x.available ? state.replace(/_/g,' ') : (x.stale && state!=='unknown' && state!=='unavailable' ? 'Stale · '+age(x.updated) : 'Unavailable'));el(k).className=color;el(k).disabled=!actions[k];
   el(k).setAttribute('aria-label',actions[k] ? names[actions[k]] : k+' unavailable');
  });
  if(s.port.available && s.port.state==='open' && s.cable.available){text('portState','Open · cable '+s.cable.state);}
  Object.keys(d.commands||{}).sort(function(a,b){return d.commands[a].at-d.commands[b].at;}).forEach(function(id){var c=d.commands[id],key=c.key==='cable'?'port':c.key;if(d.now-c.at<120){text(key+'State',c.status==='success'?'Confirmed':c.message);if(c.status==='pending'){el(key).className='pending';el(key).disabled=true;} if(c.status==='failed'||c.status==='unconfirmed'){el(key).className='amber';}}});
 }
 text('status',d.error || (d.authenticated?'Connected · refresh every 15 seconds':'Read-only · sign in to enable controls'));el('status').className=d.error?'warning':'';clock();
}
function poll() { if(polling){return;}polling=true;clearTimeout(timer);req('GET','/api/data',null,function(ok,d){polling=false;if(ok){render(d);}else{disable();text('status','Connection interrupted · retrying');el('status').className='warning';}timer=setTimeout(poll,15000);}); }
function prepare(key) {
 if(busy || !actions[key]){return;}busy=true;el(key).disabled=true;text(key+'State','Checking current state…');
 req('POST','/api/prepare',{action:actions[key]},function(ok,d){
  busy=false;if(!ok){text(key+'State',d.error);poll();return;}
  activeIntent=d;
  if(d.confirmation){text('confirmTitle',names[d.action]+'?');text('confirmText','This sends a real command to your vehicle. Check that it is safe to proceed. Confirmation expires in 30 seconds.');show('modal',true);el('cancel').focus();}
  else{execute(false);}
 });
}
function execute(confirmed){if(!activeIntent||busy){return;}var intent=activeIntent;activeIntent=null;busy=true;show('modal',false);disable();req('POST','/api/execute',{nonce:intent.nonce,confirmed:confirmed},function(ok,d){busy=false;if(!ok){text('status',d.error);}poll();});}
['door','port','ac'].forEach(function(k){el(k).onclick=function(){prepare(k);};});
el('confirm').onclick=function(){execute(true);};el('cancel').onclick=function(){activeIntent=null;show('modal',false);poll();};
el('pair').onclick=function(){
 show('pairModal',true);show('pairForm',!data || !data.authenticated);
 if(data && data.authenticated){req('POST','/api/pair-code',{},function(ok,d){text('pairMessage',ok ? 'On the iPad open this dashboard, choose Pair iPad and enter: '+d.code+' (valid for 5 minutes). This grants the iPad your dashboard control access.' : d.error);});}
 else{text('pairMessage','On a signed-in desktop, choose Pair iPad to get a one-time code.');el('pairCode').focus();}
};
el('closePair').onclick=function(){show('pairModal',false);};
el('pairForm').onsubmit=function(e){e.preventDefault();req('POST','/api/pair',{code:el('pairCode').value},function(ok,d){if(ok){el('pairCode').value='';show('pairModal',false);poll();}else{text('pairMessage',d.error);}});};
el('logout').onclick=function(){req('POST','/api/logout',{},function(){poll();});};
window.addEventListener('online',poll,false);document.addEventListener('visibilitychange',function(){if(!document.hidden){poll();}},false);
setInterval(clock,1000);poll();
}());
