/* Bid Desk v24 — Diagnose & Repair: health checks, one-tap safe repair (with backup first), error log, report for Claude */
(function(){
/* ---- error log: every crash is kept (last 60) ---- */
const ELK='errlog';let EL=[];
const kvGet=k=>DB.get('kv',k).catch(()=>null),kvPut=(k,v)=>DB.put('kv',v,k).catch(()=>{});
kvGet(ELK).then(v=>{if(Array.isArray(v))EL=v.concat(EL)});
function logErr(msg,src){const e={at:Date.now(),v:window.BD_VER||'',view:window.App?App.cur:'',msg:String(msg||'').slice(0,300),src:String(src||'').slice(0,160)};if(EL.length&&EL[EL.length-1].msg===e.msg&&e.at-EL[EL.length-1].at<5000)return;EL.push(e);EL=EL.slice(-60);kvPut(ELK,EL)}
window.addEventListener('error',e=>logErr(e.message,(e.filename||'')+':'+(e.lineno||'')));
window.addEventListener('unhandledrejection',e=>logErr('Promise: '+(e.reason&&e.reason.message||e.reason),''));
/* wrap App.go so a broken screen shows a friendly card instead of a blank page */
const _go=App.go.bind(App);App.go=function(v,p){try{return _go(v,p)}catch(e){logErr('Screen '+v+': '+e.message,'App.go');const el=document.getElementById('view');if(el)el.innerHTML=`<div class="hud col"><b>This screen had a problem</b><div class="mu">${esc(e.message)}</div><button class="btn" onclick="App.go('diagnose')">🩺 DIAGNOSE & REPAIR</button><button class="btn btn2" onclick="App.go('home')">GO HOME</button></div>`}};
/* ---- checks ---- */
const ISO=/^\d{4}-\d{2}-\d{2}$/;const DF=['due','qd','pbm','open'];
function fixDate(v){if(!v)return'';if(ISO.test(v))return v;const m=String(v).match(/(\d{1,2})[-./ ](\d{1,2}|[A-Za-z]{3,9})[-./ ](\d{2,4})/);if(m){const M={jan:1,feb:2,mar:3,apr:4,may:5,jun:6,jul:7,aug:8,sep:9,oct:10,nov:11,dec:12};let mo=isNaN(m[2])?M[m[2].slice(0,3).toLowerCase()]:+m[2];let y=+m[3];if(y<100)y+=2000;if(mo&&+m[1]<=31)return`${y}-${String(mo).padStart(2,'0')}-${String(m[1]).padStart(2,'0')}`}const d=new Date(v);return isNaN(d)?'':iso(d)}
async function keys(store){try{return await DB.tx(store,'readonly',s=>s.getAllKeys())}catch(e){return[]}}
async function run(){const R=[];const add=(g,name,st,detail,fix,safe=true)=>R.push({g,name,st,detail,fix,safe});
 /* app */
 const sw=navigator.serviceWorker&&navigator.serviceWorker.controller;let cn=[];try{cn=await caches.keys()}catch(e){}
 add('App','Version',cn.length>1?'warn':'ok',`${window.BD_VER||'?'} · ${cn.join(', ')||'no offline cache'}${cn.length>1?' · old caches left':''}`,cn.length>1?async()=>{const keep=cn.sort().slice(-1)[0];for(const c of cn)if(c!==keep)await caches.delete(c)}:null);
 add('App','Offline mode',sw?'ok':'warn',sw?'Works without internet':'Not active yet: open the app once more with internet',null);
 add('App','Screen state',window.BUSY>0&&!document.querySelector('.ld-on,#busy.on,.bx-on')?'warn':'ok',window.BUSY>0?'A task looks stuck (busy flag on)':'Nothing stuck',async()=>{window.BUSY=0;try{busy.off()}catch(e){}});
 const TV=['Overview','Decision','Pre-bid','Corrigenda','Bid prep','Submit','Result','Files','History'];add('App','Saved tab',!LS.tab||TV.includes(LS.tab)?'ok':'warn',LS.tab||'—',async()=>{LS.tab='Overview'});
 /* storage */
 let est=null;try{est=await navigator.storage.estimate()}catch(e){}const per=navigator.storage&&navigator.storage.persisted?await navigator.storage.persisted():null;
 if(est){const u=est.usage/1048576,q=est.quota/1048576;add('Storage','Phone space used',u/q>.8?'bad':u/q>.5?'warn':'ok',`${u.toFixed(0)} MB of ${q>10240?(q/1024).toFixed(0)+' GB':q.toFixed(0)+' MB'} allowed`,null)}
 add('Storage','Protected from auto-delete',per?'ok':'warn',per?'Chrome will keep your data':'Chrome may clear data when the phone is low on space',per?null:async()=>{await navigator.storage.persist()});
 /* data */
 const T_=S.tenders;const ids={};T_.forEach(t=>{ids[t.id]=(ids[t.id]||0)+1});const dup=Object.keys(ids).filter(k=>ids[k]>1);
 add('Data','Duplicate tenders',dup.length?'bad':'ok',dup.length?`${dup.length}: ${dup.slice(0,3).join(', ')}`:'None',dup.length?async()=>{const seen={};S.tenders=S.tenders.filter(t=>{if(!seen[t.id]){seen[t.id]=t;return true}const k=seen[t.id];for(const[f,v]of Object.entries(t))if(k[f]==null||k[f]===''||(Array.isArray(k[f])&&!k[f].length))k[f]=v;k.files=[...(k.files||[]),...(t.files||[]).filter(f=>!(k.files||[]).some(x=>x.fid===f.fid))];return false});await save('tenders')}:null);
 const noId=T_.filter(t=>!t.id||!String(t.id).trim());add('Data','Tenders without number',noId.length?'bad':'ok',noId.length?noId.length+' found':'None',noId.length?async()=>{noId.forEach(t=>t.id='NOID-'+uid());await save('tenders')}:null);
 const badD=T_.filter(t=>DF.some(f=>t[f]&&!ISO.test(t[f])));add('Data','Wrong date format',badD.length?'warn':'ok',badD.length?`${badD.length} tender${badD.length>1?'s':''} (e.g. ${badD[0].id})`:'All dates readable',badD.length?async()=>{badD.forEach(t=>DF.forEach(f=>{if(t[f]&&!ISO.test(t[f]))t[f]=fixDate(t[f])}));await save('tenders')}:null);
 const badS=T_.filter(t=>t.stage&&!STAGES.includes(t.stage)||!t.stage);add('Data','Unknown stage',badS.length?'warn':'ok',badS.length?badS.length+' tender(s)':'All fine',badS.length?async()=>{badS.forEach(t=>t.stage='Screening');await save('tenders')}:null);
 const arr=['files','pq','queries','log','corr','check'];const badA=T_.filter(t=>arr.some(k=>t[k]!=null&&!Array.isArray(t[k])));add('Data','Broken lists inside tenders',badA.length?'bad':'ok',badA.length?badA.length+' tender(s)':'None',badA.length?async()=>{badA.forEach(t=>arr.forEach(k=>{if(t[k]!=null&&!Array.isArray(t[k]))t[k]=[]}));await save('tenders')}:null);
 const expLive=T_.filter(t=>!t.archived&&['Screening','Decided','With heads','Pre-bid'].includes(t.stage)&&days(t.due)!==null&&days(t.due)<-3);add('Data','Expired but still live',expLive.length?'warn':'ok',expLive.length?expLive.length+' tender(s) closed more than 3 days ago':'None',expLive.length?async()=>{expLive.forEach(t=>{t.archived=true;(t.log=t.log||[]).push({at:Date.now(),what:'Archived by Repair (date over)'})});await save('tenders')}:null);
 const big=T_.filter(t=>(t.log||[]).length>300);add('Data','Very long history',big.length?'warn':'ok',big.length?big.length+' tender(s) with 300+ entries (slows the app)':'Fine',big.length?async()=>{big.forEach(t=>t.log=t.log.slice(-200));await save('tenders')}:null);
 /* files */
 const fk=new Set(await keys('files'));const refs=new Set();let miss=0;T_.forEach(t=>(t.files||[]).forEach(f=>{if(f.fid!=null){refs.add(f.fid);if(!fk.has(f.fid))miss++}}));
 add('Files','Missing files',miss?'warn':'ok',miss?`${miss} file link(s) point to nothing (file deleted)`:'All files present',miss?async()=>{T_.forEach(t=>{if(t.files)t.files=t.files.filter(f=>f.fid==null||fk.has(f.fid)||f.blob)});await save('tenders')}:null);
 const orph=[...fk].filter(k=>!refs.has(k));add('Files','Unused files taking space',orph.length?'warn':'ok',orph.length?`${orph.length} file(s) not linked to any tender`:'None',orph.length?async()=>{for(const k of orph)await DB.del('files',k)}:null);
 /* kv: OCR cache + backups */
 const kk=await keys('kv');const ocr=kk.filter(k=>/^ocr:/.test(k));const bk=kk.filter(k=>/^bk:/.test(k)).sort();
 add('Files','OCR page cache',ocr.length>800?'warn':'ok',`${ocr.length} scanned pages kept (re-reads are instant)`,ocr.length>800?async()=>{for(const k of ocr.slice(0,ocr.length-400))await DB.del('kv',k)}:null);
 add('Backup','Daily backups on phone',bk.length>10?'warn':bk.length?'ok':'warn',bk.length?`${bk.length} kept · latest ${bk[bk.length-1].slice(3)}`:'None yet',bk.length>10?async()=>{for(const k of bk.slice(0,bk.length-7))await DB.del('kv',k)}:null);
 const lb=S.settings.lastBackup;const age=lb?Math.floor((Date.now()-lb)/864e5):null;add('Backup','Backup saved to Drive',age===null||age>7?'warn':'ok',age===null?'Never: tap ☁ Save backup to Drive in Settings':`${age} day(s) ago`,null,false);
 /* setup */
 const B=window.Brain&&Brain.get();add('Setup','Offline brain',B?'ok':'bad',B?'Loaded · '+(B.v||''):'Not loaded: share BidDesk_Brain.json to Bid Desk',null,false);
 add('Setup','Heads e-mails',S.settings.headsTo?'ok':'warn',S.settings.headsTo?'Set':'Missing: load your settings file',null,false);
 add('Setup','Company data',S.settings.nascentLoaded||S.settings.company?'ok':'warn',S.settings.nascentLoaded||S.settings.company?'Loaded':'Missing: load the Nascent pack',null,false);
 /* other lists */
 const oe=(S.emd||[]).filter(e=>e.tid&&!T(e.tid));add('Data','EMD entries for deleted tenders',oe.length?'warn':'ok',oe.length?oe.length+' entr'+(oe.length>1?'ies':'y'):'None',oe.length?async()=>{S.emd=S.emd.filter(e=>!e.tid||T(e.tid));await save('emd')}:null);
 const ot=(S.tasks||[]).filter(x=>x.tid&&!T(x.tid));add('Data','Tasks for deleted tenders',ot.length?'warn':'ok',ot.length?ot.length+' task(s)':'None',ot.length?async()=>{S.tasks=S.tasks.filter(x=>!x.tid||T(x.tid));await save('tasks')}:null);
 /* network */
 add('Network','Internet',navigator.onLine?'ok':'warn',navigator.onLine?'Online':'Offline: reading and BNB work, downloads and mails need internet',null,false);
 /* errors */
 const rec=EL.filter(e=>Date.now()-e.at<7*864e5);add('Errors','Problems in the last 7 days',rec.length>5?'bad':rec.length?'warn':'ok',rec.length?`${rec.length} logged · latest: ${rec[rec.length-1].msg.slice(0,90)}`:'None',null,false);
 return R}
let LAST=null,RUNNING=false;
window.Diag={async scan(){RUNNING=true;App.refresh();try{LAST=await run()}catch(e){logErr('Diagnose: '+e.message);LAST=[]}RUNNING=false;S.settings.lastDiag=Date.now();save('settings');App.refresh()},
 async fix(i){const r=LAST[i];if(!r||!r.fix)return;await this.backup();try{await r.fix();toast('Repaired: '+r.name)}catch(e){toast('Could not repair: '+e.message,6000)}await this.scan()},
 async all(){const L=LAST.filter(r=>r.fix&&r.safe&&r.st!=='ok');if(!L.length)return toast('Nothing to repair 👍');busy('Repairing '+L.length+' item(s)…');await this.backup();let ok=0;for(const r of L){try{await r.fix();ok++}catch(e){logErr('Repair '+r.name+': '+e.message)}}busy.done(`${ok} repaired · backup kept`);await this.scan()},
 async backup(){try{const d={kind:'bd-backup',at:Date.now(),settings:S.settings};COLS.forEach(c=>d[c]=S[c]);d.tasks=S.tasks;await DB.put('kv',JSON.stringify(d),'bk:repair-'+iso(Date.now())+'-'+Date.now())}catch(e){}},
 report(){const L=LAST||[];const t=[`Bid Desk diagnose report · ${new Date().toLocaleString('en-IN')}`,`Version ${window.BD_VER||'?'} · ${navigator.userAgent.replace(/\s+/g,' ').slice(0,140)}`,`Tenders ${S.tenders.length} · inbox ${S.inbox.length}`,'',...L.filter(r=>r.st!=='ok').map(r=>`[${r.st.toUpperCase()}] ${r.g} · ${r.name}: ${r.detail}`),'','Recent errors:',...EL.slice(-15).map(e=>`${new Date(e.at).toLocaleString('en-IN')} · ${e.view} · ${e.msg} ${e.src}`)].join('\n');
  navigator.clipboard.writeText(t).then(()=>toast('Report copied: paste it to Claude in chat')).catch(()=>sheet(`<pre style="white-space:pre-wrap;font-size:12px">${esc(t)}</pre>`))},
 async update(){busy('Getting the latest version…');try{const rs=await navigator.serviceWorker.getRegistrations();for(const r of rs)await r.update();for(const c of await caches.keys())await caches.delete(c)}catch(e){}setTimeout(()=>location.reload(),600)},
 clearLog(){EL=[];kvPut(ELK,EL);App.refresh()}};
const ICO={ok:'✓',warn:'!',bad:'✕'};
V.diagnose=()=>{if(!LAST&&!RUNNING){setTimeout(()=>Diag.scan(),30)}const L=LAST||[];const bad=L.filter(r=>r.st==='bad').length,warn=L.filter(r=>r.st==='warn').length;const fixable=L.filter(r=>r.fix&&r.safe&&r.st!=='ok').length;
 const score=L.length?Math.round(L.filter(r=>r.st==='ok').length/L.length*100):0;const G=[...new Set(L.map(r=>r.g))];
 return `<div class="hud" style="display:flex;gap:16px;align-items:center"><div class="c-ring" style="width:76px;height:76px"><svg viewBox="0 0 92 92" style="width:76px;height:76px;transform:rotate(-90deg)"><circle cx="46" cy="46" r="40" fill="none" stroke="var(--card2)" stroke-width="9"/><circle cx="46" cy="46" r="40" fill="none" stroke="${bad?'var(--bad)':warn?'var(--am)':'var(--ok)'}" stroke-width="9" stroke-linecap="round" stroke-dasharray="251.3" stroke-dashoffset="${251.3*(1-score/100)}"/></svg><div class="v" style="position:absolute;inset:0;display:grid;place-items:center"><b style="font-size:19px">${RUNNING?'…':score}</b></div></div>
 <div style="flex:1"><b style="font-size:17px">${RUNNING?'Checking…':bad?bad+' problem'+(bad>1?'s':'')+' found':warn?warn+' thing'+(warn>1?'s':'')+' to look at':'All healthy'}</b><div class="mu" style="font-size:13px">${L.length} checks · data, files, storage, setup, errors${S.settings.lastDiag?' · '+new Date(S.settings.lastDiag).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'}):''}</div></div></div>
 ${fixable?`<button class="btn" onclick="Diag.all()">🛠 Repair ${fixable} item${fixable>1?'s':''} safely</button><div class="mu" style="font-size:12px;text-align:center;margin:6px 0">A backup is saved on the phone before any repair.</div>`:''}
 ${G.map(g=>`<div class="c-sec"><h3 style="font-size:15px">${esc(g)}</h3></div><div class="c-list">${L.map((r,i)=>r.g!==g?'':`<div class="c-row" style="padding:12px 16px"><div class="t"><span style="width:22px;height:22px;border-radius:7px;display:grid;place-items:center;font:700 12px var(--ff);flex:none;background:var(--${r.st==='ok'?'okb':r.st==='warn'?'amb':'badb'});color:var(--${r.st==='ok'?'ok':r.st==='warn'?'am':'bad'})">${ICO[r.st]}</span><span class="nm" style="font-size:14px;white-space:normal">${esc(r.name)}</span>${r.fix&&r.st!=='ok'?`<button class="chip" style="padding:6px 11px!important" onclick="Diag.fix(${i})">Repair</button>`:''}</div><div class="meta" style="margin:3px 0 0 32px">${esc(r.detail)}</div></div>`).join('')}</div>`).join('')}
 <div class="c-sec"><h3 style="font-size:15px">Error log</h3>${EL.length?'<a onclick="Diag.clearLog()">Clear</a>':''}</div><div class="c-list">${EL.slice(-6).reverse().map(e=>`<div class="c-row" style="padding:10px 16px"><div class="meta" style="margin:0">${new Date(e.at).toLocaleString('en-IN')} · ${esc(e.view)}</div><div style="font-size:13px">${esc(e.msg)}</div></div>`).join('')||'<div class="c-row mu" style="font-size:13.5px">No errors logged.</div>'}</div>
 <div class="row" style="gap:8px;margin-top:14px"><button class="btn btn2" style="flex:1" onclick="Diag.scan()">↻ Check again</button><button class="btn btn2" style="flex:1" onclick="Diag.report()">📋 Report for Claude</button></div>
 <button class="btn btn2" style="margin-top:8px" onclick="Diag.update()">⬆ Get latest app version</button>`};
if(typeof TITLES!=='undefined')TITLES.diagnose='Diagnose';
const _mods=V.modules;V.modules=(...a)=>_mods(...a).replace('<div class="sec">AUTOMATION</div><div class="grid2">','<div class="sec">AUTOMATION</div><div class="grid2"><div class="hud card mod" onclick="App.go(\'diagnose\')"><span style="font-size:20px">🩺</span><b style="font-size:14px">Diagnose & repair</b><span class="cnt">'+(LAST?LAST.filter(r=>r.st!=='ok').length:'')+'</span></div>');
const _set=V.settings;V.settings=(...a)=>`<div class="c-banner" style="background:var(--acs)" onclick="App.go('diagnose')"><span style="font-size:20px">🩺</span><span><b style="color:var(--ac)">Diagnose & repair</b><br>Check the app's health and fix problems in one tap.</span></div>`+_set(...a);
/* quiet weekly self-check: problems show as an alert */
setTimeout(async()=>{if(S.settings.lastDiag&&Date.now()-S.settings.lastDiag<3*864e5)return;try{LAST=await run();S.settings.lastDiag=Date.now();save('settings')}catch(e){}},9000);
const _al=window.alerts;window.alerts=function(){const A=_al();if(LAST){const b=LAST.filter(r=>r.st==='bad'&&r.fix).length;if(b)A.push({lvl:'amber',text:`App health: ${b} problem${b>1?'s':''} can be repaired in one tap`,tid:'',k:'diag'})}return A};
})();
