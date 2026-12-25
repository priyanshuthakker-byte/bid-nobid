/* Bid Desk v10 — OFFLINE BRAIN: makes the Bid/No-Bid form and the pre-bid query letter on the phone, with the SAME build scripts
   Claude uses (loaded from a private brain file). Anything the app cannot decide safely is marked "NEEDS CLAUDE". */
(function(){
/* ---------- brain storage ---------- */
let BR=null;const kvGet=async k=>{try{const db=await DB.open();return await new Promise(r=>{const q=db.transaction('kv').objectStore('kv').get(k);q.onsuccess=()=>r(q.result);q.onerror=()=>r(null)})}catch(e){return null}};
const kvPut=async(k,v)=>{const db=await DB.open();return new Promise((r,j)=>{const tx=db.transaction('kv','readwrite');tx.objectStore('kv').put(v,k);tx.oncomplete=r;tx.onerror=()=>j(tx.error)})};
kvGet('brain').then(b=>{BR=b||null});
const _sd=Imp.seed.bind(Imp);Imp.seed=async function(force,file){try{const d=JSON.parse(await file.text());if(d&&d.kind==='bd-brain'){await kvPut('brain',d);BR=d;S.settings.brainV=d.v;S.settings.brainTitle=d.title;await save('settings');toast('🧠 '+(d.title||'Brain')+' loaded. The app can now make BNB + pre-bid by itself.',6000);return App.refresh()}}catch(e){}return _sd(force,file)};
/* ---------- run Claude's own build scripts inside the phone ---------- */
let docxP=null;const loadDocx=()=>docxP||(docxP=new Promise((r,j)=>{if(window.docx)return r(window.docx);const s=document.createElement('script');s.src='docx.iife.js';s.onload=()=>r(window.docx);s.onerror=j;document.head.appendChild(s)}));
const b64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function runScript(name,D,argv){const dx=await loadDocx();if(!BR||!BR.scripts||!BR.scripts[name])throw new Error('Brain file not loaded');
 const out={};let last=0;const files={...(BR.files||{}),'/in/data.json':JSON.stringify(D)};
 const get=p=>{const k=Object.keys(files).find(f=>p.endsWith(f.replace(/^\//,'')));return k?files[k]:null};
 const fs={readFileSync:(p,enc)=>{const v=get(String(p));if(v==null)throw new Error('no file '+p);if(typeof v==='string'&&v.startsWith('b64:'))return b64(v.slice(4));return v},existsSync:p=>get(String(p))!=null,writeFileSync:(p,b)=>{out[String(p).split('/').pop()]=b;last=Date.now()},mkdirSync:()=>{}};
 const path={join:(...a)=>a.join('/').replace(/\/+/g,'/'),basename:p=>String(p).split('/').pop(),dirname:p=>String(p).split('/').slice(0,-1).join('/')||'.',resolve:(...a)=>a.join('/')};
 const DX={...dx,Packer:{...dx.Packer,toBuffer:d=>dx.Packer.toBlob(d),toBlob:d=>dx.Packer.toBlob(d)}};
 const req=n=>n==='docx'?DX:n==='fs'?fs:n==='path'?path:{};
 const proc={argv:['node','script',...argv],exit:()=>{throw new Error('script stopped')},env:{}};
 const code=BR.scripts[name].replace(/^#!.*\n/,'');
 new Function('require','process','__dirname','console','module','exports',code)(req,proc,'/skill/scripts',{log:()=>{},error:()=>{},warn:()=>{}},{},{});
 const t0=Date.now();while(Date.now()-t0<20000){await new Promise(r=>setTimeout(r,150));if(last&&Date.now()-last>700)break}
 if(!Object.keys(out).length)throw new Error('No document came out');return out}
window.Brain={runScript,get:()=>BR,buildD:t=>buildD(t),buildPBQ:(t,b)=>buildPBQ(t,b)};
/* ---------- helpers in Claude's formats ---------- */
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],DAY=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
const dmy=d=>{if(!d)return'Not Specified';const x=new Date(d+'T00:00:00');return `${String(x.getDate()).padStart(2,'0')}-${MON[x.getMonth()]}-${x.getFullYear()} (${DAY[x.getDay()]})`};
const dShort=d=>{const x=d?new Date(d+'T00:00:00'):new Date();return `${String(x.getDate()).padStart(2,'0')}-${MON[x.getMonth()]}-${x.getFullYear()}`};
const sheetD=d=>{if(!d)return'';const x=new Date(d+'T00:00:00');return `${x.getDate()} ${['January','February','March','April','May','June','July','August','September','October','November','December'][x.getMonth()]} ${x.getFullYear()}`};
const inr=n=>{n=+n;if(!n)return'Not Specified';const s=Math.round(n).toString();const l3=s.slice(-3),r=s.slice(0,-3).replace(/\B(?=(\d{2})+(?!\d))/g,',');const f='₹'+(r?r+','+l3:l3);const cr=n/1e7,lk=n/1e5;return f+(cr>=1?` (₹${+cr.toFixed(2)} Cr)`:lk>=1?` (₹${+lk.toFixed(2)} Lakh)`:'')};
const safe=s=>String(s||'').replace(/[^\w\- ]+/g,'_').replace(/\s+/g,'_').replace(/_+/g,'_').slice(0,60);
const fname=(kind,t)=>`${kind}_${safe(t.id)}${t.t247?'_T247-'+safe(t.t247):''}_${safe((t.short||t.name||'').split(/\s+/).slice(0,5).join(' '))}.docx`;
/* scope: copy the RFP's own scope section, word for word (detailed, not a summary) */
function scopeFrom(txt){if(!txt)return null;const L=txt.split(/\n+/).map(s=>s.replace(/^\s*\[p\.\d+\]\s*/,''));let st=-1;for(let i=0;i<L.length;i++){if(/^\s*(?:[\d.]+\s*|section\s+[ivx\d]+\s*[:.\-–]?\s*|chapter\s+\d+\s*[:.\-–]?\s*)?(scope of (the )?(work|services|assignment|project)|terms of reference|project scope|detailed scope)\b/i.test(L[i])&&L[i].length<120){st=i;break}}
 if(st<0)return null;const out=[];let len=0;for(let i=st+1;i<L.length&&len<16000;i++){const s=L[i].trim();if(!s)continue;if(out.length>=3&&/^\s*(?:[\d.]+\s*|section\s+[ivx\d]+\s*[:.\-–]?\s*)?(eligibility|pre-?qualification|qualification criteria|evaluation|payment (terms|schedule)|instructions to bidders|general conditions|special conditions|bid data sheet|annexure|appendix|format)\b/i.test(s)&&s.length<120)break;out.push(s.replace(/\[p\.\d+\]\s*/g,''));len+=s.length}
 if(out.length<4)return null;const blocks=[];let cur={heading:'Scope of Work (as per RFP — word to word)',bullets:[]};
 for(const s of out){const head=s.length<90&&(/^(\d+(\.\d+)*|[A-Z]\.|[ivx]+\))\s+\S/.test(s)||/^[A-Z][A-Z \-&/]{6,}$/.test(s))&&!/[.;:]$/.test(s);if(head&&cur.bullets.length){blocks.push(cur);cur={heading:s,bullets:[]}}else if(head){cur.heading=s}else cur.bullets.push(s)}
 if(cur.bullets.length)blocks.push(cur);return blocks}
function pqFrom(txt){if(!txt)return null;const L=txt.split(/\n+/);let pg='';let on=false;const out=[];
 for(const raw of L){const m=raw.match(/\[p\.(\d+)\]/);if(m)pg='p.'+m[1];const s=raw.replace(/\[p\.\d+\]\s*/g,'').trim();if(!s)continue;
  const head=s.length<110&&!/[.;]$/.test(s);
  if(head&&/(eligibility|pre-?qualification|qualification criteria|minimum (eligibility|qualification))/i.test(s)){on=true;continue}
  if(on&&head&&/(technical (evaluation|qualification)|evaluation|scope of|payment|instructions|general conditions|bid data|annexure|format|submission of|financial (bid|proposal))/i.test(s))break;
  if(on&&s.length>25){const e=Smart.extract(s);const p=(e.pq||[])[0]||{c:/turnover/i.test(s)?'Turnover':/experience|similar|work order/i.test(s)?'Similar work':/employ|staff|payroll|manpower/i.test(s)?'Manpower':/iso|cmmi|certif/i.test(s)?'Certification':/blacklist|debar/i.test(s)?'Not blacklisted':/consortium|joint venture/i.test(s)?'Consortium':'Other',req:s,our:'',st:/blacklist|debar|registered|incorporat|gst|pan/i.test(s)?'Met':'Fix by query'};
   for(const r of((BR&&BR.rules&&BR.rules.certNotes)||[])){if(new RegExp(r.re,'i').test(s)){p.st='Fix by query';p.our=(p.our?p.our+'\n':'')+r.note}}
   out.push({...p,req:s,page:pg})}}
 return out.length?out:null}
function tqFrom(txt){if(!txt)return null;const m=txt.match(/(technical (evaluation|qualification|scoring)|evaluation criteria|marking (scheme|criteria)|criteria for evaluation)[\s\S]{0,6000}/i);if(!m)return null;const lines=m[0].split(/\n+/).map(s=>s.trim().replace(/\[p\.\d+\]\s*/g,'')).filter(s=>s&&/\d/.test(s)&&/mark|point|score|weight|%/i.test(s)).slice(0,40);return lines.length>=3?lines:null}
const pageOf=(txt,frag)=>{if(!txt||!frag)return'';const i=txt.indexOf(frag.slice(0,60));if(i<0)return'';const m=txt.slice(0,i).match(/\[p\.(\d+)\](?![\s\S]*\[p\.\d+\])/);return m?'p.'+m[1]:''};
/* ---------- the BNB brain ---------- */
function buildD(t){const txt=t.rfpText||'';const x=txt?Smart.extract(txt):{pq:[]};const need=[];const today=iso(Date.now());
 const qKnown=!!(t.qd||t.pbm);const qOpen=t.qd?days(t.qd)>=0:t.pbm?days(t.pbm)>=0:(days(t.due)??1)>=0;if(!qKnown)need.push('Pre-bid query date not found: treated as OPEN (CONDITIONAL). Check the tender for the query / pre-bid date.');const all=[t.name,t.cat,t.notes,txt.slice(0,30000)].join(' ');
 if(!txt||txt.length<600||(x.pages&&txt.length/x.pages<250))need.push('RFP text not readable (scanned / not Smart-read). Claude must read the RFP.');
 const pq=pqFrom(txt)||(x.pq||[]).map((p,i)=>({...p,page:pageOf(txt,p.req)}));if(!pq.length)need.push('PQ / eligibility clauses not found in the text.');
 const fails=pq.filter(p=>p.st==='Fix by query'),unsure=fails.filter(p=>!p.our);
 if(unsure.length)need.push(`${unsure.length} PQ clause(s) need judgement (no Nascent data to compare automatically).`);
 const ex=RX.exc.test(all)||(window.skipWhy&&skipWhy(t));const jv=RX.jv.test(all);
 let verdict,vt,mode='SOLO';
 if(ex){verdict='NO-BID';vt='✗ NO-BID'}
 else if(fails.length&&qOpen){verdict='CONDITIONAL';vt=`⚠ CONDITIONAL — Resolve ${fails.length} issue${fails.length>1?'s':''} first`}
 else if(fails.length){verdict='NO-BID';vt='✗ NO-BID';need.push('Query window closed with open PQ gaps: confirm NO-BID with Claude / heads.')}
 else if(jv){verdict='CONDITIONAL';vt='⚠ CONDITIONAL — Consortium Required';mode='JV';need.push('JV / consortium plan (partner, split of work) needs Claude.')}
 else{verdict='BID';vt='✓ BID'}
 if(pq.length&&!fails.length&&!ex&&!jv&&(t.fit??60)<40){need.push('Low fit score although PQ looks met: check scope fit.')}
 const scope=scopeFrom(txt);if(!scope)need.push('Scope of Work section not found: detailed scope needs Claude.');
 const tq=tqFrom(txt);if(!tq&&/technical (evaluation|score)|QCBS/i.test(txt))need.push('Technical marking scheme found but not readable as a table.');
 if(pq.length)need.push('PQ / TQ tables are copied as text lines: check they keep the RFP table structure.');
 const val=t.value?(+t.value)*1e7:(t.emd?(+t.emd)/0.02:0);
 const snap=[['Tender No',t.id||'Not Specified'],['Tender Reference Number',t.ref||'Not Specified'],['Tender Name',t.name||'Not Specified'],['Portal Name',t.portalName||t.portal||'Not Specified'],['Procuring Authority',t.client||'Not Specified'],['Bid Publish Date',t.pub?dmy(t.pub):'Not Specified'],['Bid Submission End Date',dmy(t.due)],['Mode of Selection',/qcbs/i.test(txt)?'QCBS':/l1|lowest/i.test(txt)?'L1 (Least Cost)':'Not Specified'],['Pre-Bid Meeting Date & Mode',t.pbm?dmy(t.pbm):'Not Specified'],['Pre-Bid Query Submission Date',t.qd?dmy(t.qd):'Not Specified'],['Estimated Cost',t.value?inr(val):(t.emd?[inr(val),{asm:'Derived from EMD at 2%'}]:'Not Specified')],['Tender Fee',t.fee?inr(t.fee):'Not Specified'],['EMD',t.emd?inr(t.emd):'Not Specified'],['EMD Exemption',/msme|mse|udyam|startup/i.test(txt)?'MSE / Udyam exemption mentioned — Nascent can claim':'Not Specified'],['Performance Bank Guarantee',(txt.match(/performance (bank )?(guarantee|security)[^.\n]{0,80}?(\d{1,2}\s?%)/i)||[])[3]||'Not Specified'],['Project Execution Period',(txt.match(/(?:completion|execution|contract) period[^.\n]{0,40}?(\d{1,3}\s*(?:months?|days|years?))/i)||[])[1]||'Not Specified'],['Project Officer Name & Address',[t.cperson,t.cphone,t.cemail].filter(Boolean).join('\n')||'Not Specified'],['JV / Consortium Allowed',/consortium|joint venture/i.test(txt)?(/not (be )?allowed|not permitted/i.test(txt.match(/.{0,80}(consortium|joint venture).{0,80}/i)?.[0]||'')?'No':'Yes — check RFP clause'):'Not Specified']];
 const pqBlock=pq.length?[{type:'table',columns:['Sr. No.','Clause / Sub-Clause / Page No.','Eligibility Criteria (as per RFP)','Nascent Status','Remarks'],widths:[600,1100,4350,1300,2396],statusCol:3,rows:pq.map((p,i)=>[String(i+1),p.page||p.c,p.req,p.st==='Met'?'Met':qOpen?'Conditional':'Not Met',[p.our||{asm:'No Nascent data to compare — check'},...(p.st!=='Met'&&qOpen?[{pbq:{id:'PBQ-'+String(i+1).padStart(2,'0'),clause:p.page||p.c,short:(ql(p.c)||{}).short||'Seek clarification / relaxation'}}]:[])]])}]:[{type:'lines',lines:[{asm:'PQ clauses not read — NEEDS CLAUDE'}]}];
 const reasons=[ex?'Out of Nascent scope (never-bid type)':fails.length?`${fails.length} PQ gap(s): ${fails.map(p=>p.c).join(', ')}`:'All PQ clauses read as met',jv?'Field survey / statutory part needs a partner':'Core scope matches Nascent (GIS / e-Gov / software)',qOpen?'Pre-bid query window open till '+dShort(t.qd):'Pre-bid query window closed'];
 const D={clientBanner:{name:t.client||'Procuring Authority',lines:[t.cperson,t.cphone&&('Tel: '+t.cphone),t.cemail,t.portal].filter(Boolean)},shortName:(t.short||t.name||t.id).split(/\s+/).slice(0,6).join(' '),verdict,verdictText:vt,prepared:dShort(),pbqWindowClosed:!qOpen,prebidResponseReceived:false,snapshot:snap,bidMode:mode,
  scope:scope||[{heading:'Scope of Work',bullets:[{asm:'Scope section not found in the RFP text — NEEDS CLAUDE'}].map(x=>x.asm?'⚠ '+x.asm:x)}],
  pq:pqBlock,tq:tq?[{type:'para',text:'Technical evaluation (lines as in RFP):',italic:true},{type:'lines',lines:tq}]:[],
  notes:[...(x.risks||Tools_risk(txt)||[]).slice(0,8).map(r=>({risk:r})),...need.map(n=>({asm:'NEEDS CLAUDE: '+n}))],
  decision:{reasons:reasons.slice(0,3),deadline:dmy(t.due),daysLeft:days(t.due)??'',value:t.value?inr(val):'Not Specified',emd:t.emd?inr(t.emd):'Not Specified',pbg:snap[14][1],consortium:snap[17][1],action:verdict==='BID'?'Approve to bid and start preparation':verdict==='CONDITIONAL'?'Approve pre-bid queries before '+dShort(t.qd):'Drop — no further action'},
  tracker:{mailDate:sheetD(today),tenderId:t.id,referenceNo:t.ref||'',portal:t.portalName||t.portal||'',title:t.name||'',publishedDate:sheetD(t.pub),deadline:sheetD(t.due),preBidDate:t.pbm?sheetD(t.pbm):'',emdExemption:/msme|mse|udyam/i.test(txt)?'Yes':'No',emdAmount:t.emd?String(Math.round(t.emd)):'',processingFee:t.fee?String(Math.round(t.fee)):'',tenderAmount:t.value?String(Math.round(val)):'Not Mention',jv:/consortium|joint venture/i.test(txt)?'Yes':'No',remarks:`${verdict} — ${reasons[0]}${!t.value&&t.emd?' — Est. value '+inr(val)+' (EMD-derived)':''}`}};
 return {D,need,verdict,fails,qOpen,pq}}
const qlib=()=>(BR&&BR.qlib)||[];const qlByCat=c=>qlib().find(q=>q.when===c);const qlk=c=>qlByCat(c)||(c==='Similar work'||/experience/i.test(c)?qlByCat('Experience'):null);window.qlBy=qlk;const qlRef=c=>qlk(c);function qlRefFn(c){return qlk(c)}
window.qlFn=qlk;var qlFix=qlk;function ql(c){return qlk(c)}
/* ---------- the pre-bid brain ---------- */
function buildPBQ(t,b){const co=(()=>{try{return JSON.parse((BR.files||{})['references/company.json']||'{}')}catch(e){return{}}})();const txt=t.rfpText||'';const Q=[];
 for(const p of b.fails){const L=ql(p.c);if(!L)continue;const suggest=p.c==='Turnover'?inr((S.settings.company?.avgTurnover3||0)*1e7*0.95):'';Q.push({ref:(p.page?'RFP '+p.page+' — ':'')+p.c,content:[[p.req,0]],clarify:L.clarify.map(s=>s.replace('{suggest}',suggest)),priority:'High',short:L.short,ask:L.ask,talk:L.short})}
 if(/consortium|joint venture/i.test(txt)&&!Q.some(q=>/consortium/i.test(q.short))){const L=ql('Consortium');if(L)Q.push({ref:'RFP — Consortium / JV clause',content:[[(txt.match(/[^.\n]{0,160}(consortium|joint venture)[^.\n]{0,160}/i)||[''])[0],0]],clarify:L.clarify,priority:'Medium',short:L.short,ask:L.ask,talk:L.short})}
 if(/emd|earnest money|bid security/i.test(txt)&&/msme|mse|udyam/i.test(txt)===false){const L=ql('EMD');if(L)Q.push({ref:'RFP — EMD / Bid Security',content:[['EMD as per tender: '+(t.emd?inr(t.emd):'as specified'),0]],clarify:L.clarify,priority:'Medium',short:L.short,ask:L.ask,talk:L.short})}
 if(/penalty|liquidated damages/i.test(txt)&&!/cap|maximum of|not exceed/i.test((txt.match(/(penalty|liquidated damages)[\s\S]{0,300}/i)||[''])[0])){const L=ql('Penalty');if(L)Q.push({ref:'RFP — Penalty / LD',content:[[(txt.match(/[^.\n]{0,200}(penalty|liquidated damages)[^.\n]{0,200}/i)||[''])[0],0]],clarify:L.clarify,priority:'Medium',short:L.short,ask:L.ask,talk:L.short})}
 Q.push(...((BR&&BR.mandatory)||[]));
 const need=[];if(!b.fails.length)need.push('No PQ gaps found automatically: scope / technical queries need Claude.');if(Q.length<=2)need.push('Only the 2 standard queries were made.');
 const ad=[t.client||'The Authority'];return {D:{date:dShort(),tender:{authorityShort:(t.client||'').split(/\s+/).map(w=>w[0]).join('').slice(0,6)||'Client',fileShort:safe(t.short||t.name).slice(0,30),shortName:(t.short||t.name||'').split(/\s+/).slice(0,6).join(' '),tenderNo:t.ref||t.id,tenderId:'Tender ID '+t.id,fullName:t.name||'',addressee:ad,reference:`${t.ref||t.id} — Pre-bid queries`,queryEmail:t.cemail||'',queryDeadline:t.qd?dShort(t.qd):'',meeting:t.pbm?dShort(t.pbm):''},format:{type:'standard'},queries:Q.map((q,i)=>({...q}))},need}}
/* ---------- run + save ---------- */
async function make(id,what){const t=T(id);if(!BR)return toast('Load the brain file first (share BidDesk_Brain.json to Bid Desk).',6000);
 busy('🧠 Reading the RFP and deciding…','type');try{const b=buildD(t);let files=[];
  if(what!=='pbq'){const o=await runScript('bnb',b.D,['/in/data.json','/out/bnb.docx']);const blob=Object.values(o)[0];files.push(new File([blob],fname('BNB',t),{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}))}
  let pn=[];if(what!=='bnb'&&b.verdict!=='NO-BID'){const P=buildPBQ(t,b);pn=P.need;const o=await runScript('pbq',P.D,['/in/data.json','/out','client']);for(const[k,blob]of Object.entries(o))files.push(new File([blob],fname('PBQ',t),{type:blob.type||'application/octet-stream'}))}
  await App.addFiles(id,files);t.brain={at:Date.now(),v:BR.v,verdict:b.verdict,need:[...b.need,...pn]};if(['Screening','NEW'].includes(t.stage)||t.verdict==='NEW')t.verdict=b.verdict;await saveT(t,`🧠 Offline brain made ${files.map(f=>f.name.split('_')[0]).join(' + ')} (${b.verdict})`);
  busy.done(t.brain.need.length?`Done · ${t.brain.need.length} point(s) NEED CLAUDE`:'Done · ready for heads');App.refresh();return files}
 catch(e){busy.off();toast('Brain error: '+e.message,8000)}}
window.BrainMake=make;
window.BrainShare=async id=>{const t=T(id);const fs=[];for(const f of(t.files||[]).filter(f=>/^(BNB|PBQ)_/.test(f.name))){const b=await DB.get('files',f.fid);if(b)fs.push(new File([b],f.name,{type:b.type}))}if(navigator.canShare?.({files:fs}))navigator.share({files:fs,title:t.id}).catch(()=>{});else toast('Open the files from the Files tab')};
/* ---------- tender page block ---------- */
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t)return h;const B=t.brain;const has=(t.files||[]).some(f=>/^(BNB|PBQ)_/.test(f.name));
 const blk=`<div class="hud col" style="border-color:rgba(255,138,61,.5)"><div class="row"><span class="lbl" style="color:#FFB08F">🧠 OFFLINE BRAIN ${BR?'· '+esc(BR.v):'· NOT LOADED'}</span>${B?`<span class="tag ${B.need.length?'warn':'ok'}">${B.need.length?'NEEDS CLAUDE · '+B.need.length:'COMPLETE'}</span>`:''}</div>
 ${BR?`<div class="row" style="gap:6px;flex-wrap:wrap;justify-content:flex-start"><button class="btn" onclick="BrainMake('${esc(id)}','all')">MAKE BNB + PRE-BID</button><button class="chip" onclick="BrainMake('${esc(id)}','bnb')">BNB only</button><button class="chip" onclick="BrainMake('${esc(id)}','pbq')">Pre-bid only</button>${has?`<button class="chip" onclick="BrainShare('${esc(id)}')">↗ Share files</button>`:''}</div>${t.rfpText?'':'<span class="mu">Smart read the RFP first (⚡ Smart read on the Files tab), so the brain has the text.</span>'}`:'<span class="mu">Share <b>BidDesk_Brain.json</b> to Bid Desk once. Then this button makes the Bid/No-Bid form and pre-bid letter on your phone, in the same format Claude makes them.</span>'}
 ${B?`${B.need.map(n=>`<div class="mu" style="color:#FFB08F">● ${esc(n)}</div>`).join('')}${B.need.length?`<button class="chip" onclick="${window.toClaude?`toClaude('${esc(id)}')`:`toast('Turn on Auto BNB by Claude in Autopilot')`}">⚡ Send these points to Claude</button>`:''}<span class="mu">Made ${ago(B.at)} · verdict ${esc(B.verdict)} · files are in the Files tab with tender no. + T247 ID in the name.</span>`:''}</div>`;
 const i=h.indexOf('<div class="hud col"><div class="lbl">MY DAILY WORK');return i>0?h.slice(0,i)+blk+h.slice(i):blk+h};
/* settings: brain status */
const _set=V.settings;V.settings=()=>_set()+`<div class="hud col"><div class="lbl">🧠 BRAIN</div><span class="mu">${BR?`Loaded: <b>${esc(BR.title||BR.v)}</b>. Query arguments: ${(BR.qlib||[]).length} · standard queries: ${(BR.mandatory||[]).length}. When Claude sends a newer brain file, share it here the same way; the newest one replaces this.`:'Not loaded. Share BidDesk_Brain.json (from Claude) to Bid Desk.'}</span></div>`;
/* home: needs-claude count */
const _home=V.home;V.home=()=>{const h=_home();const n=S.tenders.filter(t=>!t.archived&&t.brain&&t.brain.need.length).length;if(!n)return h;const c=`<div class="hud card row" onclick="App.go('tenders')"><span style="font-size:22px">🧠</span><span style="flex:1"><b>${n} tender${n>1?'s':''} need Claude</b><div class="mu">The offline brain marked points it could not decide safely</div></span></div>`;const i=h.indexOf('<div class="qa">');return i>0?h.slice(0,i)+c+h.slice(i):c+h};
})();
/* v10.1 — easier loading: any shared file can be loaded as a Bid Desk file, direct file picker, one-tap flow */
(function(){
const pick=`<label class="btn" style="text-align:center">📂 CHOOSE FILE FROM PHONE<input type="file" class="hide" onchange="Imp.seed(true,this.files[0]).then(()=>App.refresh())"></label>`;
window.loadAny=async k=>{const x=S.inbox.find(i=>i._k===k);if(!x)return;try{const d=JSON.parse(await x.blob.text());if(!d||typeof d!=='object')throw 0}catch(e){return toast('This file is not a Bid Desk file (brain / settings / data).')}closeSheet();await Imp.seed(true,x.blob);await DB.del('inbox',k);await loadInbox();App.refresh()};
/* Inbox: add a load button on every non-document file */
const _inb=V.inbox;V.inbox=()=>{const h=_inb();const L=(S.inbox||[]).filter(x=>!/\.(pdf|docx?|xlsx?|csv|zip|rar|7z|jpe?g|png)$/i.test(x.name||''));return (L.length?`<div class="hud col" style="border-color:#FF8A3D"><div class="lbl">BID DESK FILES FROM CLAUDE</div>${L.map(x=>`<div class="row"><span style="flex:1;min-width:0">${esc(x.name||'file')}</span><button class="btn" style="width:auto;padding:8px 14px" onclick="loadAny(${x._k})">LOAD</button></div>`).join('')}</div>`:'')+h};
/* Settings + Home: direct picker */
const _set=V.settings;V.settings=()=>`<div class="hud col" style="border-color:#FF8A3D"><div class="lbl">LOAD A FILE FROM CLAUDE</div><span class="mu">Brain, mail settings, Nascent data or past work: tap, then pick the file from Downloads.</span>${pick}</div>`+_set();
const _home=V.home;V.home=()=>{const h=_home();if(window.Brain&&Brain.get())return h;const c=`<div class="hud col" style="border-color:#FF8A3D"><b>🧠 Load the brain to make BNB + pre-bid on this phone</b><span class="mu">Download BidDesk_Brain.json from the Claude chat, then tap below and pick it from Downloads.</span>${pick}</div>`;const i=h.indexOf('<div class="qa">');return i>0?h.slice(0,i)+c+h.slice(i):c+h};
/* after Smart read is saved: offer BNB right away */
if(window.Smart&&Smart.save){const _sv=Smart.save.bind(Smart);Smart.save=async function(...a){const r=await _sv(...a);const id=App.param;setTimeout(()=>{if(Brain.get()&&T(id)?.rfpText)sheet(`<b style="font-size:16px">RFP read ✓</b><div class="mu">Make the Bid/No-Bid form and pre-bid letter now?</div><button class="btn" onclick="closeSheet();BrainMake('${esc(id)}','all')">🧠 MAKE BNB + PRE-BID</button><button class="btn btn2" onclick="closeSheet()">LATER</button>`)},600);return r}}
})();
/* v10.2 — Setup check: shows what is loaded on this phone */
(function(){
const items=()=>[['🧠 Brain (makes BNB + pre-bid)',!!(window.Brain&&Brain.get()),'BidDesk_Brain.json'],['✉ Mail settings (heads, signature)',!!S.settings.headsTo,'BidDesk_My_Mail_Settings.json'],['🏢 Nascent data (certificates, projects, staff)',!!S.settings.nascentLoaded,'BidDesk_Nascent_Data.json'],['📚 Past work (221 tenders)',S.tenders.length>=100||!!S.settings.seeded,'BidDesk_Past_Work.json'],['🔔 Notifications allowed',typeof Notification!=='undefined'&&Notification.permission==='granted',null]];
TITLES.setup='Setup check';
V.setup=()=>{const L=items();const ok=L.filter(x=>x[1]).length;return `<div class="aicard"><span class="lbl">SETUP CHECK · ${ok}/${L.length} DONE</span><div class="mu">Green = already loaded on this phone. Red = still to do: tap its button and pick that file from Downloads.</div></div>
 ${L.map(([l,d,f])=>`<div class="hud row" style="flex-direction:row;align-items:center;gap:8px;border-color:${d?'rgba(74,222,128,.5)':'rgba(255,107,107,.6)'}"><span style="font-size:20px">${d?'✅':'❌'}</span><span style="flex:1;min-width:0"><b>${l}</b>${d?'':`<div class="mu">${f?'File: '+f:'Allow notifications'}</div>`}</span>${d?'':f?`<label class="chip">Load<input type="file" class="hide" onchange="Imp.seed(true,this.files[0]).then(()=>App.go('setup'))"></label>`:`<button class="chip" onclick="Notification.requestPermission().then(()=>App.go('setup'))">Allow</button>`}</div>`).join('')}`};
const _home=V.home;V.home=()=>{const h=_home();const L=items();const miss=L.filter(x=>!x[1]).length;if(!miss)return h;const c=`<div class="hud card row" onclick="App.go('setup')" style="border-color:rgba(255,107,107,.6)"><span style="font-size:22px">🧩</span><span style="flex:1"><b>Setup: ${miss} thing${miss>1?'s':''} still to load</b><div class="mu">Tap to see what is pending on this phone</div></span></div>`;return c+h};
const _set=V.settings;V.settings=()=>`<div class="hud card row" onclick="App.go('setup')"><span style="font-size:20px">🧩</span><span style="flex:1"><b>Setup check</b><div class="mu">What is loaded on this phone</div></span></div>`+_set();
})();
(function(){const s=document.createElement('style');s.textContent='#top>div:not(.row){min-width:0;flex:1}#crumb{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#title{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:clamp(18px,5.4vw,26px)!important;line-height:1.15}';document.head.appendChild(s)})();
