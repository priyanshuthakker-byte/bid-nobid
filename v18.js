/* Bid Desk v18 — daily status mail to heads · backup to Drive + merge on laptop · re-tender / similar reuse · tracker row copy · expiry alerts */
(function(){
const today=()=>iso(Date.now());const D=d=>d?fmtD(d):'—';
const short=t=>(t.short||t.name||t.id||'').replace(/\s+/g,' ').slice(0,70);
/* ---------- 1. DAILY STATUS MAIL ---------- */
function statusBody(){const td=today();const L=S.tenders.filter(t=>!t.archived&&LIVE.includes(t.stage));
 const newT=S.tenders.filter(t=>t.created&&iso(t.created)===td&&!t.archived);
 const upd=[];S.tenders.forEach(t=>(t.log||[]).forEach(l=>{if(l.at&&iso(l.at)===td&&/noted|corrigendum|extension|pre-bid response|meeting|heads|said/i.test(l.what||''))upd.push(`- ${t.id} (${short(t)}): ${l.what}`)}));
 const heads=L.filter(t=>t.stage==='With heads');
 const dl=[];L.forEach(t=>[['Query deadline',t.qd],['Pre-bid meeting',t.pbm],['Bid submission',t.due]].forEach(([k,d])=>{const n=days(d);if(d&&n!==null&&n>=0&&n<=7)dl.push({n,s:`- ${D(d)} · ${k}: ${t.id} (${short(t)})`})}));dl.sort((a,b)=>a.n-b.n);
 const sub=L.filter(t=>t.stage==='Submitted');
 const P=(h,a)=>a.length?`\n${h}\n${a.join('\n')}\n`:'';
 return `Namaste Team,\n\nPlease find today's tender status (${D(td)}):\n`+
  P(`New tenders received (${newT.length}):`,newT.map(t=>`- ${t.id} (${short(t)})${t.src?' — '+t.src:''}`))+
  P(`Updates from portals today (${upd.length}):`,upd.slice(0,15))+
  P(`Awaiting your decision (${heads.length}):`,heads.map(t=>`- ${t.id} (${short(t)}) ${t.sentHeads?' — BNB sent '+D(t.sentHeads):''}${t.qd&&days(t.qd)>=0?' · queries due '+D(t.qd):''}`))+
  P(`Deadlines in the next 7 days (${dl.length}):`,dl.slice(0,20).map(x=>x.s))+
  P(`Submitted, result awaited (${sub.length}):`,sub.map(t=>`- ${t.id} (${short(t)})`))+
  `\nLive tenders: ${L.length}.\n\nRegards,\n${S.settings.mySig||''}`}
window.statusMail=()=>{const to=S.settings.headsTo||'';if(!to){toast('Add the heads e-mail IDs first: Settings → MY MAILS');return App.go('settings')}let b=statusBody();if(b.length>1800)b=b.slice(0,1750)+'\n…(more in Bid Desk)\n\nRegards,\n'+(S.settings.mySig||'');S.settings.lastStatus=today();save('settings');location.href=`mailto:${to}?subject=${encodeURIComponent('Daily Tender Status – '+D(today()))}&body=${encodeURIComponent(b)}`};
window.statusPreview=()=>sheet(`<b style="font-size:16px">Daily status mail</b><div class="mu">To the heads, in your words. Gmail opens with it ready; you send it.</div><pre style="white-space:pre-wrap;font:13px/1.45 Inter,system-ui;background:rgba(255,255,255,.04);padding:12px;border-radius:14px;max-height:50vh;overflow:auto">${esc(statusBody())}</pre><button class="btn" onclick="closeSheet();statusMail()">✉ OPEN IN GMAIL</button>`);
/* ---------- 2. BACKUP to Drive + MERGE on laptop ---------- */
const kvp=async(k,v)=>{try{const db=await DB.open();await new Promise(r=>{const tx=db.transaction('kv','readwrite');tx.objectStore('kv').put(v,k);tx.oncomplete=r;tx.onerror=r})}catch(e){}};
const snap=()=>{const d={v:2,kind:'bd-backup',at:Date.now(),device:/Mobi/.test(navigator.userAgent)?'phone':'laptop',settings:S.settings};COLS.forEach(c=>d[c]=S[c].map(x=>c!=='tenders'?x:{...x,files:(x.files||[]).map(({blob,...f})=>f)}));return d};
async function autoBackup(){const td=today();if(S.settings.autoBk===td)return;const d=snap();await kvp('bk:'+td,JSON.stringify(d));S.settings.autoBk=td;S.settings.lastBackup=Date.now();await save('settings')}
setTimeout(()=>autoBackup().catch(()=>{}),6000);
window.Backup={async toDrive(){const d=snap();const f=new File([JSON.stringify(d)],`BidDesk_Backup_${today()}.json`,{type:'application/json'});S.settings.lastBackup=Date.now();save('settings');
  if(navigator.canShare?.({files:[f]}))return navigator.share({files:[f],title:'Bid Desk backup'}).then(()=>toast('Choose "Drive" → save in a folder "Bid Desk". On the laptop, open it with Restore / merge.',7000)).catch(()=>{});
  const a=document.createElement('a');a.href=URL.createObjectURL(f);a.download=f.name;a.click();toast('Backup downloaded. Upload it to your Google Drive "Bid Desk" folder.',6000)},
 async merge(file){if(!file)return;let d;try{d=JSON.parse(await file.text())}catch(e){return toast('Not a Bid Desk backup file')}if(!d||!COLS.some(c=>Array.isArray(d[c])))return toast('Not a Bid Desk backup file');
  let add=0,upd=0;for(const c of COLS){if(!Array.isArray(d[c]))continue;const key=c==='tenders'?'id':(d[c][0]&&('id'in d[c][0])?'id':null);if(!key){continue}
   for(const x of d[c]){const i=S[c].findIndex(y=>y[key]===x[key]);if(i<0){S[c].push(c==='tenders'?{...x,files:(x.files||[]).filter(f=>f.fid==null||false)}:x);add++}else if((x.upd||0)>(S[c][i].upd||0)){const keepFiles=S[c][i].files;S[c][i]={...x,files:keepFiles||x.files||[]};upd++}}await save(c)}
  toast(`Merged: ${add} new, ${upd} updated. Nothing was deleted.`,6000);App.refresh()}};
/* ---------- 3. RE-TENDER / SIMILAR ---------- */
const W=s=>new Set(String(s||'').toLowerCase().replace(/[^a-z0-9 ]/g,' ').split(/\s+/).filter(w=>w.length>3&&!/^(tender|attempt|second|third|retender|selection|agency|appointment|services|work|works|providing|supply|development|implementation|project|nagar|corporation|municipal|authority|department)$/.test(w)));
const jac=(a,b)=>{let i=0;a.forEach(x=>{if(b.has(x))i++});return i/Math.max(1,a.size+b.size-i)};
function similar(t){const a=W(t.name+' '+(t.cat||''));const cl=String(t.client||'').toLowerCase().split(/[ ,()]+/).filter(w=>w.length>4);
 return S.tenders.filter(o=>o!==t&&o.id!==t.id).map(o=>{const s=jac(a,W(o.name+' '+(o.cat||'')));const sameC=cl.length&&cl.some(w=>String(o.client||'').toLowerCase().includes(w));return{o,s:s+(sameC?0.25:0),sameC}}).filter(x=>x.s>=0.5&&(x.sameC||x.s>=0.6)).sort((x,y)=>y.s-x.s).slice(0,4)}
window.similarOf=similar;
window.reuseQ=(to,from)=>{const t=T(to),o=T(from);const q=(o.queries||[]).map(x=>({...x,sent:false,id:uid()}));if(!q.length)return toast('No queries saved on that tender');t.queries=[...(t.queries||[]),...q];saveT(t,`Reused ${q.length} pre-bid queries from ${o.id}`);toast(`${q.length} queries copied. Edit them in the Pre-bid tab.`);App.refresh()};
/* ---------- 4. TRACKER ROW ---------- */
const COLS_T=['mailDate','tenderId','referenceNo','portal','title','publishedDate','deadline','__','preBidDate','__','__','__','__','emdExemption','emdAmount','processingFee','tenderAmount','jv','remarks'];
function trackerOf(t){let tr=null;try{if(window.Brain&&Brain.get())tr=Brain.buildD(t).D.tracker}catch(e){}
 if(!tr){const sd=d=>d?new Date(d+'T00:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'long',year:'numeric'}):'';tr={mailDate:sd(t.sentHeads||today()),tenderId:t.id,referenceNo:t.ref||'',portal:t.portalName||t.portal||'',title:t.name||'',publishedDate:sd(t.pub),deadline:sd(t.due),preBidDate:sd(t.pbm),emdExemption:/^no/i.test(t.emdExempt||'')?'No':t.emdExempt?'Yes':'',emdAmount:t.emd?String(Math.round(t.emd)):'',processingFee:t.fee?String(Math.round(t.fee)):'',tenderAmount:t.value?String(Math.round(t.value*1e7)):'Not Mention',jv:/^no/i.test(t.jvAllowed||'')?'No':t.jvAllowed?'Yes':'',remarks:`${t.verdict||''}`}}
 return COLS_T.map(k=>k==='__'?'':String(tr[k]??'').replace(/[\t\r\n]+/g,' '))}
window.copyRows=async ids=>{const rows=ids.map(id=>trackerOf(T(id)).join('\t')).join('\n');try{await navigator.clipboard.writeText(rows);toast(`📋 ${ids.length} tracker row${ids.length>1?'s':''} copied. In your BNB Excel tap the first cell → Paste.`,6000)}catch(e){sheet(`<b>Copy this row</b><textarea rows="6" style="width:100%">${esc(rows)}</textarea>`)}};
/* ---------- 5. EXPIRY ALERTS (vault) ---------- */
const _al=window.alerts;window.alerts=function(){const a=_al();const seen=new Set(a.map(x=>x.text));(S.vault||[]).forEach(v=>{const items=[];if(v.expiry)items.push(['expires',v.expiry]);String(v.notes||'').replace(/surveillance[^0-9]{0,20}(\d{1,2})[-\/.](\d{1,2})[-\/.](\d{4})/gi,(m,d,mo,y)=>{items.push(['surveillance audit',`${y}-${mo.padStart(2,'0')}-${d.padStart(2,'0')}`]);return m});
  items.forEach(([k,d])=>{const n=days(d);if(n!==null&&n<=30&&n>=-7){const text=`${v.name}: ${k} ${n<0?'was '+(-n)+' days ago':'in '+n+' days'} (${fmtD(d)})`;if(!seen.has(text)){seen.add(text);a.push({lvl:n<=7?'red':'amber',text,k:'vault'})}}})});
 const h=new Date().getHours();if(h>=17&&S.settings.lastStatus!==today()&&S.tenders.some(t=>!t.archived&&LIVE.includes(t.stage)))a.push({lvl:'amber',text:'Daily status mail to heads not sent today (Home → Status mail)',k:'status'});return a};
/* ---------- UI hooks ---------- */
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t)return h;const sim=similar(t);
 const b=`${sim.length?`<div class="hud col" style="padding:14px"><b style="font:700 15px Inter,system-ui">🔁 Earlier similar tenders</b>${sim.map(({o,sameC})=>`<div class="h-act" style="padding:9px 0"><span class="ic">${/attempt|re-?tender|2nd|3rd/i.test(t.name)&&sameC?'🔁':'≈'}</span><span style="min-width:0;flex:1" onclick="App.go('tender','${esc(o.id)}')"><b>${esc(short(o))}</b><small>${esc(o.id)} · ${esc(o.stage)}${o.verdict?' · '+esc(o.verdict):''}${(o.heads||[]).length?' · heads: '+esc((o.heads.slice(-1)[0].note||o.heads.slice(-1)[0].k||'').slice(0,40)):''}</small></span>${(o.queries||[]).length?`<button class="chip" onclick="reuseQ('${esc(id)}','${esc(o.id)}')">Reuse ${o.queries.length} queries</button>`:''}</div>`).join('')}</div>`:''}
 <div class="row" style="gap:8px;flex-wrap:wrap;justify-content:flex-start;margin:4px 0 8px"><button class="chip" onclick="copyRows(['${esc(id)}'])">📋 Copy BNB tracker row</button></div>`;
 const i=h.indexOf('<div class="hud col" style="padding:14px"><div class="row" style="justify-content:space-between"><b style="font:700 15px Inter,system-ui">Nascent fit');return i>0?h.slice(0,i)+b+h.slice(i):h+b};
const _home=V.home;V.home=()=>{const h=_home();const btn=`<button onclick="statusPreview()"><span>✉</span>Status mail</button>`;return h.replace('<div class="qa2">','<div class="qa2" style="grid-template-columns:repeat(5,1fr)">'+btn)};
const _set=V.settings;V.settings=()=>`<div class="hud col"><b>☁ Backup &amp; laptop</b><div class="mu">The app keeps a backup on this phone every day by itself. Save one to your Google Drive regularly. On the laptop: open the same Bid Desk link → Settings → Restore / merge → pick the backup from Drive. Merge never deletes anything: newer changes win.</div><div class="row" style="gap:8px;flex-wrap:wrap"><button class="btn" style="width:auto" onclick="Backup.toDrive()">☁ SAVE BACKUP TO DRIVE</button><label class="btn btn2" style="width:auto;text-align:center">⇄ RESTORE / MERGE<input type="file" class="hide" accept=".json,application/json" onchange="Backup.merge(this.files[0])"></label></div><span class="mu">Last backup: ${S.settings.lastBackup?ago(S.settings.lastBackup):'never'}</span></div>`+_set();
})();
