/* Bid Desk v4 — daily-use gaps: Ask-the-RFP, full-text RFP search, client contacts (tap to call/mail/WhatsApp),
   add to calendar (.ics), bulk select, tender pack zip, safe storage + backup reminder, background deadline alerts,
   quick date chips, data-completeness, desktop layout */
(function(){
const css=document.createElement('style');css.textContent=`
@media (min-width:900px){main{max-width:1180px}#view .col:has(> .swipe-wrap){display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.qa{grid-template-columns:repeat(8,1fr)}}
.sel .card{outline:2px dashed rgba(63,224,255,.25)}.picked{outline:2px solid var(--or)!important}
#bulk{position:fixed;left:12px;right:12px;bottom:92px;z-index:8;max-width:796px;margin:0 auto;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.hit{background:rgba(255,138,61,.3);border-radius:3px;padding:0 2px}.qd{display:flex;gap:6px;margin-top:4px}.qd button{font-size:11px;padding:6px 9px}
a.chip{text-decoration:none;display:inline-flex;align-items:center;gap:4px}.meter{height:6px;border-radius:3px;background:rgba(63,224,255,.15)}.meter i{display:block;height:6px;border-radius:3px;background:var(--am)}`;document.head.appendChild(css);

/* ---- keep data safe: persistent storage, usage, backup reminder ---- */
(async()=>{try{if(navigator.storage?.persist&&!(await navigator.storage.persisted()))await navigator.storage.persist()}catch(e){}})();
const _bk=Rep.backup.bind(Rep);Rep.backup=async function(){await _bk();S.settings.lastBackup=Date.now();save('settings')};
const _alerts=window.alerts;window.alerts=function(){const A=_alerts();const lb=S.settings.lastBackup;if(S.tenders.length&&(!lb||Date.now()-lb>7*864e5))A.push({lvl:'info',text:`Backup ${lb?'last taken '+Math.floor((Date.now()-lb)/864e5)+' days ago':'not taken yet'}: Modules → Settings → Download backup`,tid:null,k:'bk'});return A};
const _set=V.settings;V.settings=()=>_set()+`<div class="hud col"><div class="lbl">STORAGE</div><span class="mu" id="stg">Checking…</span></div>`;
async function stg(){const e=$('stg');if(!e)return;try{const q=await navigator.storage.estimate(),p=await navigator.storage.persisted?.();e.textContent=`Using ${(q.usage/1048576).toFixed(1)} MB of ${(q.quota/1073741824).toFixed(1)} GB · ${p?'Protected: Android will not clear it':'Not yet protected: keep using the app and it will be'} · Last backup: ${S.settings.lastBackup?new Date(S.settings.lastBackup).toLocaleDateString('en-IN'):'never'}`}catch(x){e.textContent='Storage info not available'}}

/* ---- background deadline alerts (works when app is closed, Chrome decides timing) ---- */
(async()=>{try{const r=await navigator.serviceWorker?.ready;if(r?.periodicSync&&S.settings.notify){const st=await navigator.permissions.query({name:'periodic-background-sync'});if(st.state==='granted')await r.periodicSync.register('bd-deadlines',{minInterval:12*3600*1000})}}catch(e){}})();

/* ---- client contacts on tenders ---- */
TF.push(['cperson','Client contact person'],['cphone','Contact phone'],['cemail','Contact e-mail'],['portal','Portal / link']);
function contactBar(t){if(!t.cperson&&!t.cphone&&!t.cemail&&!t.portal)return`<div class="mu">No client contact yet. Add it in Overview (Smart read fills it when the RFP has it).</div>`;
 const ph=(t.cphone||'').replace(/[^\d+]/g,'');return`<div class="row" style="justify-content:flex-start;gap:6px;flex-wrap:wrap"><span class="mu" style="flex:1 1 100%">${[t.cperson,t.cphone,t.cemail].filter(Boolean).map(esc).join(' · ')}</span>${ph?`<a class="chip" href="tel:${esc(ph)}">📞 Call</a><a class="chip" href="https://wa.me/${esc(ph.replace(/^\+?/,'').replace(/^0/,'91'))}">WhatsApp</a>`:''}${t.cemail?`<a class="chip" href="mailto:${esc(t.cemail)}?subject=${encodeURIComponent(t.id+' · '+(t.name||''))}">✉ Mail</a>`:''}${t.portal?`<a class="chip" href="${esc(/^https?:/.test(t.portal)?t.portal:'https://'+t.portal)}" target="_blank" rel="noopener">🌐 Portal</a>`:''}</div>`}
const _ex=Smart.extract;Smart.extract=function(txt){const x=_ex.call(Smart,txt);const em=txt.match(/[\w.+-]+@(?:[\w-]+\.)+(?:gov\.in|nic\.in|in|org|com)/i);if(em)x.cemail=em[0];const ph=txt.match(/(?:phone|tel|mobile|contact)[^\d+]{0,12}(\+?91[\s-]?)?(\d{2,5}[\s-]?\d{6,8}|\d{10})/i);if(ph)x.cphone=(ph[1]||'')+ph[2];const cp=txt.match(/(?:contact person|nodal officer|officer in charge)\s*[:\-]?\s*((?:Shri|Smt|Mr|Ms|Dr)\.?\s*[A-Z][A-Za-z.\s]{3,40}?)(?:,|\n|\(|\s{2})/);if(cp)x.cperson=cp[1].trim();return x};
const _sv=Smart.save.bind(Smart);Smart.save=async function(eid){const x=this._x||{};const txt=this._txt||'';await _sv(eid);const id=(document.getElementById('x_id')?.value||eid||'').trim()||App.param;const t=T(App.param)||T(id);if(t){if(!t.cemail&&x.cemail)t.cemail=x.cemail;if(!t.cphone&&x.cphone)t.cphone=x.cphone;if(!t.cperson&&x.cperson)t.cperson=x.cperson;t.rfpText=txt.slice(0,250000);await saveT(t);App.refresh()}};

/* ---- Ask this RFP (offline, from the text Smart read pulled out) ---- */
window.askRfp=function(id){const t=T(id);const q=($('askq')?.value||'').trim();const out=$('askout');if(!q||!out)return;
 if(!t.rfpText){out.innerHTML='<span class="mu">Run Smart read on this tender first so Bid Desk has the RFP text.</span>';return}
 const words=q.toLowerCase().replace(/[^\w\s]/g,' ').split(/\s+/).filter(w=>w.length>2&&!['the','and','for','what','which','are','how','much','is','of','in','to','does','there','any','this','tender','rfp'].includes(w));
 const sents=t.rfpText.replace(/\s+/g,' ').split(/(?<=[\.;:])\s+(?=[A-Z(\[0-9])/);let page='';const scored=[];
 for(const s of sents){const pm=s.match(/\[p\.(\d+)\]/);if(pm)page=pm[1];const ls=s.toLowerCase();let sc=0;words.forEach(w=>{if(ls.includes(w))sc+=w.length>5?2:1});if(sc)scored.push({s:s.replace(/\[p\.\d+\]/g,'').trim(),sc,page})}
 scored.sort((a,b)=>b.sc-a.sc);const top=scored.slice(0,5);const re=new RegExp('('+words.map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|')+')','gi');
 out.innerHTML=top.length?top.map(r=>`<div style="border-top:1px solid rgba(63,224,255,.12);padding:8px 0;font-size:13px;line-height:1.45">${esc(r.s.slice(0,420)).replace(re,'<span class="hit">$1</span>')}${r.page?`<div class="mu">RFP page ${r.page}</div>`:''}</div>`).join(''):'<span class="mu">Nothing found for those words. Try other words (e.g. “penalty”, “payment”, “manpower”).</span>'};

/* ---- tender page additions: contact bar, quick dates, ask RFP, calendar, pack, completeness ---- */
function completeness(t){const need=[['name','Name'],['client','Client'],['due','Closing date'],['qd','Query deadline'],['value','Value'],['emd','EMD'],['cemail','Client e-mail']];const miss=need.filter(([k])=>!t[k]);return{pct:Math.round((need.length-miss.length)/need.length*100),miss:miss.map(m=>m[1])}}
const _ten=V.tender;V.tender=function(id){const h=_ten(id);const t=T(id);if(!t)return h;const c=completeness(t);
 const extra=`<div class="hud col"><div class="row"><span class="lbl">CLIENT CONTACT</span><span class="mu">${c.pct}% details filled</span></div>${contactBar(t)}<div class="meter"><i style="width:${c.pct}%"></i></div>${c.miss.length?`<span class="mu">Missing: ${c.miss.join(', ')}</span>`:''}
 <div class="grid3"><button class="btn btn2" onclick="ics('${esc(t.id)}')">📅 CALENDAR</button><button class="btn btn2" onclick="packZip('${esc(t.id)}')">⬇ FILE PACK</button><button class="btn btn2" onclick="shareT('${esc(t.id)}')">↗ SHARE</button></div></div>
 <div class="hud col"><div class="lbl">ASK THIS RFP</div><div class="row"><input id="askq" placeholder="e.g. payment terms, penalty, manpower, turnover" onkeydown="if(event.key==='Enter')askRfp('${esc(t.id)}')"><button class="chip on" onclick="askRfp('${esc(t.id)}')">Ask</button></div><div class="chips">${['Payment terms','Penalty','Manpower','Turnover','Consortium','Timeline','EMD exemption','Scope'].map(w=>`<button class="chip" onclick="$('askq').value='${w}';askRfp('${esc(t.id)}')">${w}</button>`).join('')}</div><div id="askout">${t.rfpText?'':'<span class="mu">Run Smart read once to enable answers from the RFP (works offline).</span>'}</div></div>`;
 const i=h.indexOf('<div class="tabs">');return h.slice(0,i)+extra+h.slice(i)};

/* quick date chips under date inputs */
function quickDates(){document.querySelectorAll('#view input[type=date],#sbody input[type=date]').forEach(inp=>{if(inp._qd)return;inp._qd=1;const d=document.createElement('div');d.className='qd';[['Today',0],['+3d',3],['+7d',7],['+15d',15],['Clear',null]].forEach(([l,n])=>{const b=document.createElement('button');b.type='button';b.className='chip';b.textContent=l;b.onclick=()=>{inp.value=n===null?'':iso(Date.now()+n*864e5);inp.dispatchEvent(new Event('change'))};d.appendChild(b)});inp.after(d)})}

/* ---- calendar file (.ics) for one tender or all ---- */
window.ics=function(id){const L=id?[T(id)]:S.tenders.filter(t=>!t.archived&&LIVE.includes(t.stage));const ev=[];
 L.forEach(t=>[['qd','Query deadline'],['pbm','Pre-bid meeting'],['due','Bid closing']].forEach(([k,l])=>{if(t[k])ev.push(['BEGIN:VEVENT',`UID:${t.id.replace(/\W/g,'')}-${k}@biddesk`,`DTSTAMP:${new Date().toISOString().replace(/[-:]/g,'').slice(0,15)}Z`,`DTSTART;VALUE=DATE:${t[k].replace(/-/g,'')}`,`SUMMARY:${l}: ${(t.name||t.id).replace(/[,;\n]/g,' ')}`,`DESCRIPTION:${t.id}${t.t247?' · T247 '+t.t247:''} · ${(t.client||'').replace(/[,;\n]/g,' ')}`,'BEGIN:VALARM','TRIGGER:-P1D','ACTION:DISPLAY','DESCRIPTION:Tomorrow','END:VALARM','END:VEVENT'].join('\r\n'))}));
 if(!ev.length)return toast('No dates to add yet');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Nascent Bid Desk//EN',...ev,'END:VCALENDAR'].join('\r\n')],{type:'text/calendar'}));a.download=id?`${id.replace(/[^\w-]/g,'_')}_dates.ics`:'BidDesk_all_dates.ics';a.click();toast(`${ev.length} date${ev.length>1?'s':''} ready. Open the file to add to Google Calendar (1-day reminder included).`,6000)};
const _cal=V.calendar;V.calendar=()=>_cal()+`<button class="btn btn2" onclick="ics()">📅 ADD ALL DEADLINES TO GOOGLE CALENDAR</button>`;

/* ---- tender file pack (zip of all its files + summary) ---- */
window.packZip=async function(id){const t=T(id);if(!window.JSZip)return toast('Zip tool not loaded. Check internet.');if(!(t.files||[]).length)return toast('No files on this tender yet');toast('<div class="skel" style="width:70%"></div>',3000);const z=new JSZip();const base=`${t.id}${t.t247?'_T247_'+t.t247:''}`.replace(/[^\w-]/g,'_');
 for(const f of t.files){const b=f.fid!=null?await DB.get('files',f.fid):f.blob;if(b)z.file(f.name,b)}z.file(base+'_summary.txt',`${t.id}${t.t247?' · T247 '+t.t247:''}\n${t.name}\n${t.client}\nVerdict: ${t.verdict} · Stage: ${t.stage} · Fit: ${t.fit??'-'}\nQuery: ${fmtD(t.qd)} · Pre-bid: ${fmtD(t.pbm)} · Closes: ${fmtD(t.due)}\nEMD: ${t.emd||'-'} · Value: ${t.value||'-'} Cr\n\nHistory:\n${(t.log||[]).map(l=>new Date(l.at).toLocaleString('en-IN')+' · '+l.what).join('\n')}`);
 const blob=await z.generateAsync({type:'blob'});const f=new File([blob],base+'_pack.zip',{type:'application/zip'});if(navigator.canShare?.({files:[f]})){try{await navigator.share({files:[f],title:base})}catch(e){}}else{const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=f.name;a.click()}};

/* ---- bulk select on Tenders list ---- */
let sel=null;const _tv=V.tenders;V.tenders=()=>_tv().replace('<div class="mu">',`<div class="row"><button class="chip ${sel?'on':''}" onclick="bulk()">${sel?'Done selecting':'☐ Select'}</button></div><div class="mu">`);
window.bulk=()=>{sel=sel?null:new Set();App.refresh()};
function bulkBar(){let b=$('bulk');if(!sel||App.cur!=='tenders'){b?.remove();$('view').classList.remove('sel');return}$('view').classList.add('sel');if(!b){b=document.createElement('div');b.id='bulk';b.className='hud';document.body.appendChild(b)}
 b.innerHTML=`<b>${sel.size} selected</b><select id="bkStage" style="width:auto;flex:1"><option value="">Move to…</option>${STAGES.map(s=>`<option>${s}</option>`).join('')}</select><button class="chip" onclick="bulkDo('arch')">Archive</button><button class="chip" onclick="bulkDo('xls')">Excel</button><button class="chip" onclick="bulkDo('ics')">Calendar</button>`;$('bkStage').onchange=e=>bulkDo('stage',e.target.value);
 document.querySelectorAll('#view [data-tid]').forEach(el=>{el.classList.toggle('picked',sel.has(el.dataset.tid));if(el._bk)return;el._bk=1;el.addEventListener('click',ev=>{if(!sel)return;ev.stopImmediatePropagation();ev.preventDefault();const id=el.dataset.tid;sel.has(id)?sel.delete(id):sel.add(id);el.classList.toggle('picked');$('bulk').querySelector('b').textContent=sel.size+' selected'},true)})}
window.bulkDo=async(a,v)=>{if(!sel?.size)return toast('Tap tenders to select them');const ids=[...sel];
 if(a==='stage'&&v){for(const id of ids){const t=T(id);t.stage=v;touch(t,'Moved to '+v+' (bulk)')}await save('tenders');toast(`${ids.length} moved to ${v}`)}
 if(a==='arch'){for(const id of ids){const t=T(id);t.archived=true;touch(t,'Archived (bulk)')}await save('tenders');toast(`${ids.length} archived`)}
 if(a==='xls'){xlsx(`Tenders_selected_${iso(Date.now())}.xlsx`,[['Tenders',[['Tender No.','T247 ID','Name','Client','Value (₹ Cr)','EMD (₹)','Query deadline','Bid closing','Verdict','Stage'],...ids.map(id=>{const t=T(id);return[t.id,t.t247,t.name,t.client,t.value||'',t.emd||'',fmtD(t.qd),fmtD(t.due),t.verdict,t.stage]})],[22,12,50,30,10,12,14,14,13,12]]])}
 if(a==='ics'){const keep=S.tenders;const L=ids.map(T);const fake=L.map(t=>({...t,archived:false,stage:LIVE.includes(t.stage)?t.stage:'Decided'}));S.tenders=fake;ics();S.tenders=keep}
 sel=null;App.refresh()};

/* ---- full-text search inside RFPs (global search) ---- */
const _gs=App.gsearch.bind(App);App.gsearch=function(){_gs();const q=$('gq').value.toLowerCase().trim();if(q.length<4)return;const R=S.tenders.filter(t=>t.rfpText&&t.rfpText.toLowerCase().includes(q)).slice(0,6);
 if(R.length)$('gres').insertAdjacentHTML('beforeend','<div class="lbl" style="margin-top:8px">INSIDE RFPs</div>'+R.map(t=>{const i=t.rfpText.toLowerCase().indexOf(q);return`<div class="card" style="padding:8px 0;border-top:1px solid rgba(63,224,255,.15)" onclick="App.go('tender','${esc(t.id)}')"><b>${esc(t.id)}</b><div class="mu">…${esc(t.rfpText.slice(Math.max(0,i-60),i+100).replace(/\[p\.\d+\]/g,''))}…</div></div>`}).join(''))};

/* ---- run after each render ---- */
const _r=App.refresh.bind(App);App.refresh=function(){_r();quickDates();bulkBar();if(App.cur==='settings')stg()};
App.refresh();
})();
