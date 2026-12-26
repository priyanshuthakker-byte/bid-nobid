/* Bid Desk v9 — keep data clean: auto-skip what Nascent never bids, auto-archive expired, merge duplicates, clean-up tools for every list, module sidebar */
(function(){
const today=iso(Date.now());
/* ---------- 1. NEVER-BID rules (editable) ---------- */
const DEF=[['Software licence / subscription sale','licen[cs]e(s)? (supply|renewal|procurement|purchase)|supply of (software )?licen[cs]e|subscription (renewal|purchase)|oracle licen|microsoft licen|adobe|autocad licen|arcgis licen|antivirus|anti-virus|ms office|windows licen|esri licen'],
 ['Hardware / IT equipment supply','supply of (desktop|laptop|computer|server|printer|scanner|ups|router|switch|tablet|cctv|camera|projector|hardware|it equipment)|procurement of (desktop|laptop|computer|server|printer|scanner|ups|hardware|it equipment|tablets?)|purchase of (desktop|laptop|computer|printer|hardware)|rate contract for (computer|printer|hardware)'],
 ['AMC / maintenance only','annual maintenance contract|\\bamc\\b(?! of (gis|portal|software|application))|comprehensive maintenance of (computer|hardware|ups|ac|lift)|maintenance of (lift|ac|air condition|dg set|generator)'],
 ['Civil / construction','construction of|civil work|road work|building work|repair (of|and) (road|building)|renovation|interior work|plastering|paving|drain(age)? work|bridge construction'],
 ['Manpower / outsourcing only','manpower (supply|outsourcing|services)|outsourcing of (manpower|staff)|deployment of (data entry|manpower)|supply of manpower|hiring of (staff|personnel|drivers)'],
 ['Facility services','housekeeping|security guard|security services|sanitation|cleaning services|pest control|gardening|horticulture'],
 ['Printing / stationery','printing of|stationery|forms printing|offset printing|flex printing'],
 ['Vehicles / transport','hiring of (vehicle|car|taxi|bus)|vehicle hire|transport services|supply of vehicles'],
 ['Medical / drugs / lab','supply of (medicine|drugs|reagents|medical)|surgical|pathology|diagnostic kits|hospital equipment'],
 ['Food / catering / events','catering|canteen|mess services|event management|tent|decoration'],
 ['Electrical / plumbing / furniture','electrical work|electrification|plumbing|furniture|air conditioner|solar (panel|plant)|street ?light'],
 ['Uniforms / goods supply','uniform|garments|shoes|blankets|sports goods|kitchen items|groceries']];
const rules=()=>S.settings.skipRules||DEF;const keep=/\b(design(ing)?,? develop|develop(ment)? (and|&|of)|implementation of|web ?gis|gis (based|portal|application)|e-?gov|portal development|application development|software development)\b/i;
window.skipWhy=t=>{if(t.verdictBy==='me'||t.keep)return null;const txt=[t.name,t.cat,/^Risks:/.test(t.notes||'')?'':t.notes].join(' ').toLowerCase();for(const[l,r]of rules()){try{if(new RegExp(r,'i').test(txt)){if(keep.test(txt)&&/licen|hardware|supply|amc/i.test(l))return null;return l}}catch(e){}}return null};
function skip(t,why){t.skipped=why;t.skipAt=Date.now();t.stage='Dropped';t.archived=true;t.dropReason=why;touch(t,'Auto-skipped: '+why)}
/* ---------- 2. sweep: skip / expire / duplicates / old junk ---------- */
async function clean(silent){let s=0,e=0,d=0;const PRE=['Screening','Decided'];
 for(const t of S.tenders){if(t.archived)continue;
  if(PRE.includes(t.stage)&&S.settings.autoSkip!==false){const w=skipWhy(t);if(w){skip(t,w);s++;continue}}
  const dd=days(t.due);if(PRE.includes(t.stage)&&dd!==null&&dd<0&&S.settings.autoExpire!==false){t.archived=true;t.stage='Dropped';t.skipped='Closing date passed before decision';t.skipAt=Date.now();touch(t,'Auto-archived: closing date passed');e++}}
 const seen={};for(const t of S.tenders){const k=(t.t247&&'T'+t.t247)||String(t.id).toUpperCase().replace(/\s+/g,'');if(!k)continue;if(seen[k]&&seen[k]!==t){const a=seen[k],keepT=(a.upd||0)>=(t.upd||0)?a:t,drop=keepT===a?t:a;for(const f in drop)if((keepT[f]===''||keepT[f]==null||keepT[f]===0)&&drop[f])keepT[f]=drop[f];keepT.files=[...(keepT.files||[]),...(drop.files||[]).filter(f=>!(keepT.files||[]).some(x=>x.name===f.name))];keepT.log=[...(keepT.log||[]),...(drop.log||[])];drop._dup=true;d++;seen[k]=keepT}else seen[k]=t}
 if(d)S.tenders=S.tenders.filter(t=>!t._dup);
 const doneDays=S.settings.taskKeep??7;const before=S.tasks.length;S.tasks=S.tasks.filter(x=>!(x.st==='Done'&&x.doneAt&&Date.now()-x.doneAt>doneDays*864e5));
 if(S.log&&S.log.length>3000)S.log=S.log.slice(-3000);
 const ik=S.settings.inboxKeep??15;try{for(const x of(S.inbox||[]))if(x.at&&Date.now()-x.at>ik*864e5){await DB.del('inbox',x._k)}await loadInbox()}catch(err){}
 if(s||e||d){await save('tenders')}if(before!==S.tasks.length)await save('tasks');S.settings.lastClean=Date.now();await save('settings');
 if(!silent&&(s||e||d))toast(`Cleaned: ${s} skipped (Nascent doesn't bid), ${e} expired archived, ${d} duplicates merged`,6000);return{s,e,d}}
window.cleanUp=clean;setTimeout(()=>clean(true).then(()=>App.refresh()),2500);
const _st=window.saveT;window.saveT=async function(t,w){if(t&&['Screening','Decided'].includes(t.stage)&&!t.archived&&S.settings.autoSkip!==false){const y=skipWhy(t);if(y){skip(t,y);setTimeout(()=>toast(`Skipped: ${y}. Tap Modules → Skipped to restore.`,5000),300)}}return _st(t,w)};
/* tasks: remember when done */
const _sv=window.save;window.save=async function(c){if(c==='tasks')S.tasks.forEach(x=>{if(x.st==='Done'&&!x.doneAt)x.doneAt=Date.now();if(x.st!=='Done')delete x.doneAt});return _sv(c)};
/* ---------- 3. alerts: clear / hide ---------- */
const _al=window.alerts;window.alerts=function(){const a=_al();const D=S.settings.dis||{};return S.settings.showHidden?a:a.filter(x=>!D[x.text])};
window.Clear={
 alerts(){const D={};alerts().forEach(x=>D[x.text]=today);S.settings.dis={...(S.settings.dis||{}),...D};save('settings');App.refresh();toast('Alerts cleared. New ones will still show.')},
 unhide(){S.settings.dis={};save('settings');App.refresh()},
 async inbox(){if(!confirm('Delete all '+(S.inbox||[]).length+' items in Inbox?'))return;for(const x of(S.inbox||[]))await DB.del('inbox',x._k);await loadInbox();App.refresh();toast('Inbox cleared')},
 async tasksDone(){const n=S.tasks.filter(x=>x.st==='Done').length;S.tasks=S.tasks.filter(x=>x.st!=='Done');await save('tasks');App.refresh();toast(n+' done tasks cleared')},
 async log(){const cut=Date.now()-180*864e5;const n=S.log.length;S.log=S.log.filter(x=>(x.at||0)>cut);await save('log');App.refresh();toast((n-S.log.length)+' old log rows removed')},
 async rfpText(){let n=0;S.tenders.filter(t=>t.archived&&t.rfpText).forEach(t=>{delete t.rfpText;n++});await save('tenders');toast(n+' archived RFP texts removed (space freed)')},
 async archivedOld(){const cut=Date.now()-365*864e5;const L=S.tenders.filter(t=>t.archived&&(t.upd||0)<cut&&!['Won','Submitted','Lost'].includes(t.stage));if(!L.length)return toast('Nothing older than 1 year');if(!confirm(`Delete ${L.length} archived dropped/skipped tenders older than 1 year? Won/Submitted/Lost are kept.`))return;S.tenders=S.tenders.filter(t=>!L.includes(t));await save('tenders');App.refresh();toast(L.length+' old tenders deleted')},
 async orphanFiles(){try{const used=new Set(S.tenders.flatMap(t=>(t.files||[]).map(f=>f.fid)).filter(x=>x!=null));const db=await DB.open();const keys=await new Promise((r,j)=>{const q=db.transaction('files').objectStore('files').getAllKeys();q.onsuccess=()=>r(q.result);q.onerror=()=>j(q.error)});let n=0;for(const k of keys)if(!used.has(k)){await DB.del('files',k);n++}toast(n+' unused files removed')}catch(e){toast('Could not check files on this phone')}},
 async tender(id){if(!confirm('Delete tender '+id+' and its files from Bid Desk? This cannot be undone.'))return;const t=T(id);for(const f of(t?.files||[]))if(f.fid!=null)try{await DB.del('files',f.fid)}catch(e){}S.tenders=S.tenders.filter(x=>x.id!==id);S.tasks=S.tasks.filter(x=>x.tid!==id);await save('tenders');await save('tasks');App.go('tenders');toast('Tender deleted')},
 restore(id){const t=T(id);t.archived=false;t.stage='Screening';t.keep=true;delete t.skipped;touch(t,'Restored from Skipped (will not be auto-skipped again)');save('tenders');App.refresh();toast('Restored')}};
/* ---------- 4. screens ---------- */
TITLES.skipped='Skipped';TITLES.cleanup='Clean up';TITLES.skiprules='Never-bid rules';
V.skipped=()=>{const L=S.tenders.filter(t=>t.skipped).sort((a,b)=>(b.skipAt||0)-(a.skipAt||0));const g={};L.forEach(t=>(g[t.skipped]=g[t.skipped]||[]).push(t));
 return `<div class="aicard"><span class="lbl">AUTO-SKIPPED · ${L.length}</span><div class="mu">Tenders Nascent never bids (licence sale, hardware supply, AMC-only, civil, manpower…) and tenders that closed before a decision go here by themselves, so your lists stay clean. Tap Restore if one was wrong; it will not be skipped again.</div></div>
 <div class="row" style="gap:8px"><button class="btn btn2" onclick="App.go('skiprules')">EDIT RULES</button><button class="btn btn2" onclick="cleanUp(false).then(()=>App.refresh())">RUN NOW</button></div>
 ${Object.entries(g).map(([k,a])=>`<div class="sec">${esc(k).toUpperCase()} · ${a.length}</div>${a.slice(0,40).map(t=>`<div class="hud row" style="flex-direction:row;align-items:center;gap:8px;text-align:left"><span style="flex:1;min-width:0" onclick="App.go('tender','${esc(t.id)}')"><b>${esc(t.id)}</b><div class="mu">${esc((t.name||'').slice(0,80))}</div></span><button class="chip" onclick="Clear.restore('${esc(t.id)}')">Restore</button></div>`).join('')}`).join('')||'<div class="hud mu">Nothing skipped yet.</div>'}`};
V.skiprules=()=>`<div class="aicard"><span class="lbl">NEVER-BID RULES</span><div class="mu">If a new tender's name matches one of these, it is skipped automatically. Tenders that also say design / development / implementation / GIS portal are kept.</div></div>
 ${rules().map(([l,r],i)=>`<div class="hud col"><div class="row"><b style="flex:1">${esc(l)}</b><button class="chip" onclick="const R=[...rules0()];R.splice(${i},1);S.settings.skipRules=R;save('settings');App.refresh()">Remove</button></div><textarea rows="2" onchange="const R=[...rules0()];R[${i}]=[R[${i}][0],this.value];S.settings.skipRules=R;save('settings')">${esc(r)}</textarea></div>`).join('')}
 <div class="hud col"><div class="lbl">ADD A RULE</div><input id="nr_l" placeholder="Name, e.g. Insurance"><input id="nr_r" placeholder="Words separated by |  e.g. insurance|mediclaim"><button class="btn" onclick="const l=document.getElementById('nr_l').value.trim(),r=document.getElementById('nr_r').value.trim();if(!l||!r)return;S.settings.skipRules=[...rules0(),[l,r]];save('settings');App.refresh()">ADD</button><button class="btn btn2" onclick="S.settings.skipRules=null;save('settings');App.refresh()">RESET TO DEFAULT</button></div>`;
window.rules0=rules;
V.cleanup=()=>{const c={inbox:(S.inbox||[]).length,done:S.tasks.filter(x=>x.st==='Done').length,hid:Object.keys(S.settings.dis||{}).length,log:S.log.length,arch:S.tenders.filter(t=>t.archived).length,sk:S.tenders.filter(t=>t.skipped).length};
 const r=(l,n,fn,tip)=>`<div class="hud row" style="flex-direction:row;align-items:center;gap:8px;text-align:left"><span style="flex:1"><b>${l}</b><div class="mu">${tip}</div></span><span class="tag">${n}</span><button class="chip" onclick="${fn}">Clear</button></div>`;
 return `<div class="aicard"><span class="lbl">CLEAN UP</span><div class="mu">Bid Desk also cleans by itself every time it opens: skips never-bid tenders, archives expired ones, merges duplicates (same tender no. / T247 ID), removes done tasks after ${S.settings.taskKeep??7} days and Inbox items after ${S.settings.inboxKeep??15} days.</div></div>
 ${r('Inbox (shared files)',c.inbox,'Clear.inbox()','All shared files waiting in Inbox')}
 ${r('Done tasks',c.done,'Clear.tasksDone()','Tasks already marked Done')}
 ${r('Alerts',alerts().length,'Clear.alerts()','Hide current alerts; new ones still come')}
 ${c.hid?`<div class="hud row" style="flex-direction:row;align-items:center;gap:8px"><span style="flex:1"><b>Hidden alerts</b></span><span class="tag">${c.hid}</span><button class="chip" onclick="Clear.unhide()">Show again</button></div>`:''}
 ${r('Activity log older than 6 months',c.log,'Clear.log()','Keeps the last 6 months')}
 ${r('RFP text of archived tenders',c.arch,'Clear.rfpText()','Frees phone space, tender stays')}
 ${r('Archived tenders older than 1 year',c.arch,'Clear.archivedOld()','Won / Submitted / Lost are always kept')}
 ${r('Unused files',"?",'Clear.orphanFiles()','Files no tender uses any more')}
 <div class="hud col"><div class="lbl">AUTOMATIC</div>
 <div class="row"><span>Auto-skip never-bid tenders</span>${sw(S.settings.autoSkip!==false,"v=>{S.settings.autoSkip=v;save('settings')}")}</div>
 <div class="row"><span>Auto-archive expired (closed before decision)</span>${sw(S.settings.autoExpire!==false,"v=>{S.settings.autoExpire=v;save('settings')}")}</div>
 <div class="row"><span>Delete done tasks after (days)</span><input type="number" style="width:70px" value="${S.settings.taskKeep??7}" onchange="S.settings.taskKeep=+this.value;save('settings')"></div>
 <div class="row"><span>Delete Inbox items after (days)</span><input type="number" style="width:70px" value="${S.settings.inboxKeep??15}" onchange="S.settings.inboxKeep=+this.value;save('settings')"></div>
 <button class="btn" onclick="cleanUp(false).then(()=>App.refresh())">CLEAN NOW</button></div>
 <div class="row"><button class="btn btn2" onclick="App.go('skipped')">SKIPPED · ${c.sk}</button></div>`};
/* clear buttons on existing screens */
const add=(v,html)=>{const f=V[v];if(f)V[v]=(...a)=>html(...a)+f(...a)};
add('alerts',()=>`<div class="row" style="gap:8px;margin-bottom:6px"><button class="chip" onclick="Clear.alerts()">✕ Clear all</button>${Object.keys(S.settings.dis||{}).length?`<button class="chip" onclick="Clear.unhide()">Show hidden (${Object.keys(S.settings.dis).length})</button>`:''}</div>`);
add('inbox',()=>(S.inbox||[]).length?`<div class="row" style="gap:8px;margin-bottom:6px"><button class="chip" onclick="Clear.inbox()">🗑 Clear inbox (${S.inbox.length})</button><span class="mu">Auto-clears after ${S.settings.inboxKeep??15} days</span></div>`:'');
const _lv=window.listView;window.listView=function(c){const h=_lv(c);return c==='tasks'&&S.tasks.some(x=>x.st==='Done')?`<div class="row" style="margin-bottom:6px"><button class="chip" onclick="Clear.tasksDone()">✓ Clear done tasks</button></div>`+h:h};
const _ten=V.tender;V.tender=id=>{const t=T(id);const h=_ten(id);if(!t)return h;return (t.skipped?`<div class="hud row" style="border-color:#FF8A3D"><span style="flex:1"><b>Skipped:</b> ${esc(t.skipped)}</span><button class="chip" onclick="Clear.restore('${esc(id)}')">Restore</button></div>`:'')+h+`<button class="btn btn2" style="margin-top:10px;color:#FF6B6B" onclick="Clear.tender('${esc(id)}')">🗑 DELETE THIS TENDER</button>`};
/* ---------- 5. SIDEBAR for modules ---------- */
const sc=document.createElement('style');sc.textContent=`#sbar{position:fixed;top:0;bottom:0;left:0;width:84vw;max-width:330px;z-index:80;background:#08131F;border-right:1px solid rgba(63,224,255,.2);transform:translateX(-102%);transition:transform .3s cubic-bezier(.3,1.2,.4,1);overflow-y:auto;padding:14px 12px 90px;box-shadow:10px 0 40px rgba(0,0,0,.5)}#sbar.open{transform:none}
#sbk{position:fixed;inset:0;z-index:79;background:rgba(0,0,0,.5);opacity:0;pointer-events:none;transition:opacity .25s}#sbk.open{opacity:1;pointer-events:auto}
#sbar .grid2{display:flex!important;flex-direction:column;gap:2px}#sbar .mod{flex-direction:row!important;align-items:center;gap:10px;padding:9px 10px!important;min-height:0!important;border:none!important;background:none!important;box-shadow:none!important}#sbar .mod.cur{background:rgba(63,224,255,.12)!important;border-radius:10px}
#sbar .sec{margin:12px 6px 4px;font-size:10px}#hamb{background:none;border:1px solid rgba(63,224,255,.3);color:#3FE0FF;width:38px;height:38px;border-radius:12px;font-size:18px;margin-right:8px;flex:none}
#sbf{width:100%;margin:6px 0 4px}
@media(min-width:1000px){#sbar{transform:none;width:260px;box-shadow:none}#sbk{display:none}body{padding-left:260px}#hamb{display:none}#nav{left:260px!important}}`;document.head.appendChild(sc);
const bar=document.createElement('aside');bar.id='sbar';const bk=document.createElement('div');bk.id='sbk';document.body.append(bk,bar);
window.Side={open(){Side.draw();bar.classList.add('open');bk.classList.add('open');hap&&hap(8)},close(){bar.classList.remove('open');bk.classList.remove('open')},
 draw(q){let h=V.modules();h=h.replace(/onclick="App\.go\(/g,'onclick="Side.close();App.go(');bar.innerHTML=`<div class="row"><b style="font:700 15px Orbitron,sans-serif;flex:1">BID DESK</b><button class="chip" onclick="Side.close()">✕</button></div>
 <input id="sbf" placeholder="Find a module…" oninput="Side.f(this.value)">
 <div class="mod hud card" onclick="Side.close();App.go('home')">🏠 <b>Home</b></div>${h}`;
 bar.querySelectorAll('.mod').forEach(m=>{const oc=m.getAttribute('onclick')||'';if(oc.includes(`'${App.cur}'`))m.classList.add('cur')})},
 f(q){q=q.toLowerCase();bar.querySelectorAll('.mod').forEach(m=>m.style.display=m.textContent.toLowerCase().includes(q)?'':'none');bar.querySelectorAll('.sec').forEach(s=>s.style.display=q?'none':'')}};
bk.onclick=Side.close;
const top=document.getElementById('top');if(top&&!document.getElementById('hamb')){const b=document.createElement('button');b.id='hamb';b.textContent='☰';b.setAttribute('aria-label','Modules menu');b.onclick=Side.open;top.insertBefore(b,top.firstChild)}
/* swipe from left edge opens, swipe left closes */
let sx=null;document.addEventListener('touchstart',e=>{const x=e.touches[0].clientX;sx=(x<22||bar.classList.contains('open'))?x:null},{passive:true});
document.addEventListener('touchend',e=>{if(sx===null)return;const dx=e.changedTouches[0].clientX-sx;if(!bar.classList.contains('open')&&dx>60)Side.open();else if(bar.classList.contains('open')&&dx<-60)Side.close();sx=null},{passive:true});
const _go=App.go.bind(App);App.go=function(...a){const r=_go(...a);if(innerWidth>=1000)Side.draw();return r};if(innerWidth>=1000)setTimeout(()=>Side.draw(),600);
window.addEventListener('popstate',()=>{if(bar.classList.contains('open'))Side.close()});
/* modules page: add new entries */
const _mod=V.modules;V.modules=()=>_mod().replace('<div class="sec">AUTOMATION</div><div class="grid2">',`<div class="sec">AUTOMATION</div><div class="grid2"><div class="hud card mod" onclick="App.go('skipped')"><span style="font-size:20px">⏭</span><b style="font-size:14px">Skipped</b><span class="cnt">${S.tenders.filter(t=>t.skipped).length}</span></div><div class="hud card mod" onclick="App.go('cleanup')"><span style="font-size:20px">🧹</span><b style="font-size:14px">Clean up</b></div>`);
})();
