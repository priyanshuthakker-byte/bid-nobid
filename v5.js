/* Bid Desk v5 — AUTOPILOT (app acts by itself) + SEND TO CLAUDE (auto BNB via Gmail, no laptop) */
(function(){
const AP=[['tasks','Create next tasks when a tender changes stage'],['deadline','Move tenders whose closing date passed (not submitted) to Dropped'],['result','Remind to check result 30 days after submission'],['refund','Create EMD refund task 30 days after Lost / Dropped'],['archive','Archive Dropped / Lost tenders after 30 days'],['emd','Create EMD request task 10 days before closing'],['prebid','Create "send pre-bid queries" task when heads approve'],['corrfix','Create "revise BNB form" task when a corrigendum affects eligibility']];
const apOn=k=>S.settings.apMaster!==false&&(S.settings.ap||{})[k]!==false;const cOn=()=>S.settings.claudeOn===true;
const addTask=(tid,title,dueDays,prio='Normal',key)=>{const k=key||tid+'|'+title;if(S.tasks.some(x=>x.key===k))return false;S.tasks.unshift({id:uid(),key:k,title,tid,owner:'Me',due:dueDays==null?'':iso(Date.now()+dueDays*864e5),prio,st:'To do',auto:true});return true};
const dueRel=(d,off)=>d?Math.max(0,days(d)+off):null;
const apLog=[];const did=s=>{apLog.unshift({at:Date.now(),s});S.settings.apLog=[...apLog,...(S.settings.apLog||[])].slice(0,60)};

/* stage-change actions */
const _ms=window.moveStage;window.moveStage=async function(id,s){await _ms(id,s);const t=T(id);if(!t||!apOn('tasks'))return;let n=0;
 if(s==='With heads')n+=addTask(id,`Follow up heads: ${t.id}`,2,'High');
 if(s==='Pre-bid')n+=addTask(id,`Send pre-bid queries: ${t.id}`,t.qd?dueRel(t.qd,0):1,'High');
 if(s==='Bid prep'){n+=addTask(id,`Arrange EMD / BG ₹${t.emd?(+t.emd).toLocaleString('en-IN'):'—'}: ${t.id}`,t.due?dueRel(t.due,-7):3,'High');n+=addTask(id,`Ask CA for turnover / net-worth certificate: ${t.id}`,t.due?dueRel(t.due,-6):3);n+=addTask(id,`Collect CVs of key personnel: ${t.id}`,t.due?dueRel(t.due,-5):4);n+=addTask(id,`Technical proposal ready: ${t.id}`,t.due?dueRel(t.due,-3):5,'High');n+=addTask(id,`Final check + upload: ${t.id}`,t.due?dueRel(t.due,-1):6,'High')}
 if(s==='Submitted')n+=addTask(id,`Check result / technical opening: ${t.id}`,30);
 if(['Lost','Dropped'].includes(s)&&S.emd.some(e=>e.tid===id&&e.status==='Paid'))n+=addTask(id,`Ask EMD refund: ${t.id}`,30,'High');
 if(n){await save('tasks');did(`${n} task${n>1?'s':''} created for ${t.id} (${s})`);save('settings');toast(`Autopilot: ${n} task${n>1?'s':''} added for this stage`,3500)}};
const _ho=App.headsOk.bind(App);App.headsOk=async function(id){await _ho(id);if(apOn('prebid')&&addTask(id,`Send pre-bid queries (heads OK): ${id}`,T(id)?.qd?dueRel(T(id).qd,0):1,'High')){await save('tasks');did('Pre-bid task after heads OK: '+id)}};

/* daily sweep */
async function sweep(){let ch=0;const now=Date.now();
 for(const t of S.tenders){if(t.archived)continue;const d=days(t.due);
  if(apOn('deadline')&&d!==null&&d<0&&['Screening','Decided','With heads','Pre-bid','Bid prep'].includes(t.stage)){t.stage='Dropped';t.dropReason='Closing date passed';touch(t,'Autopilot: closing date passed → Dropped');did(`${t.id} closed on ${fmtD(t.due)} → Dropped`);ch++}
  if(apOn('archive')&&['Dropped','Lost'].includes(t.stage)&&now-(t.upd||0)>30*864e5){t.archived=true;touch(t,'Autopilot: archived');ch++}
  if(apOn('emd')&&LIVE.includes(t.stage)&&t.stage!=='Submitted'&&t.emd&&d!==null&&d>=0&&d<=10&&!S.emd.some(e=>e.tid===t.id)){if(addTask(t.id,`Arrange EMD ₹${(+t.emd).toLocaleString('en-IN')}: ${t.id}`,Math.max(0,d-3),'High',t.id+'|emd'))did('EMD task: '+t.id)}
  if(apOn('result')&&t.stage==='Submitted'&&t.submit?.date&&days(t.submit.date)<-30){if(addTask(t.id,`Result still awaited: ${t.id}`,0,'Normal',t.id+'|res'))did('Result check task: '+t.id)}
  if(apOn('corrfix')&&(t.corr||[]).some(c=>!c.done&&/eligib|scope/i.test(c.impact||''))){if(addTask(t.id,`Revise BNB form (corrigendum): ${t.id}`,1,'High',t.id+'|corr'+(t.corr.length)))did('Revise-BNB task: '+t.id)}}
 if(ch)await save('tenders');await save('tasks');S.settings.lastSweep=now;await save('settings')}
window.apSweep=sweep;setTimeout(()=>sweep().then(()=>App.refresh()),1500);

/* ---------- SEND TO CLAUDE: automatic BNB / pre-bid / heads mail via Gmail ---------- */
const TAG=t=>`[BIDDESK] ${t.id}${t.t247?' | T247 '+t.t247:''} | ${(t.name||'').slice(0,70)}`;
window.toClaude=async function(id){if(!cOn())return toast('Turn ON "Auto BNB by Claude" in Modules → Autopilot first.');const t=T(id);const files=[];for(const f of(t.files||[])){const b=f.fid!=null?await DB.get('files',f.fid):f.blob;if(b)files.push(new File([b],f.name,{type:b.type||'application/octet-stream'}))}
 if(!files.length)return toast('Add the RFP / tender zip to this tender first (Files tab or Share).');
 const body=`Tender no.: ${t.id}\nT247 ID: ${t.t247||'-'}\nName: ${t.name||'-'}\nClient: ${t.client||'-'}\nQuery deadline: ${fmtD(t.qd)} · Pre-bid: ${fmtD(t.pbm)} · Closes: ${fmtD(t.due)}\nEMD: ${t.emd||'-'} · Value: ${t.value||'-'} Cr\nApp verdict (auto): ${t.verdict} · Fit ${t.fit??'-'}\nAction: BNB form + pre-bid queries + heads mail as draft\n\nSent from Bid Desk. Send this mail to yourself.`;
 const tot=files.reduce((s,f)=>s+f.size,0);if(tot>24*1048576)toast('Files are over 24 MB: Gmail may refuse. Share only the main RFP if it fails.',6000);
 if(navigator.canShare?.({files})){try{await navigator.share({title:TAG(t),text:body,files});t.sentClaude=Date.now();t.queue=true;await saveT(t,'Sent to Claude by mail (auto BNB)');toast('Choose Gmail → To: yourself → Send. Claude picks it up within 2 hours and leaves the BNB + mail draft in Gmail.',9000);App.refresh()}catch(e){}}
 else{navigator.clipboard?.writeText(TAG(t));toast('Sharing files is not supported here. Subject copied: attach the RFP in Gmail and send to yourself.',8000)}};

/* ---------- Autopilot screen + settings + home card ---------- */
TITLES.autopilot='Autopilot';
V.autopilot=()=>{const L=S.settings.apLog||[];return `<div class="aicard"><span class="lbl" style="color:#FFB08F">✦ AUTOPILOT</span><div style="font-size:14px;line-height:1.45">Bid Desk now acts by itself: it creates the next tasks when a tender moves, drops tenders whose closing date passed, reminds you about EMD, results and refunds, and archives old ones. Every action can be undone and every rule switched off below.</div></div>
 <div class="hud col"><div class="row"><b style="font-size:15px">Autopilot (master switch)</b>${sw(S.settings.apMaster!==false,`v=>{S.settings.apMaster=v;save('settings');App.refresh()}`)}</div><span class="mu">OFF = the app does nothing by itself.</span></div><div class="hud col" style="${S.settings.apMaster===false?'opacity:.4;pointer-events:none':''}"><div class="lbl">RULES</div>${AP.map(([k,l])=>`<div class="row"><span style="font-size:14px">${l}</span>${sw(apOn(k),`v=>{S.settings.ap=S.settings.ap||{};S.settings.ap['${k}']=v;save('settings')}`)}</div>`).join('')}<button class="btn btn2" onclick="apSweep().then(()=>{App.refresh();toast('Autopilot ran')})">RUN NOW</button></div>
 <div class="hud col"><div class="row"><b style="font-size:15px">Auto BNB by Claude</b>${sw(cOn(),`v=>{S.settings.claudeOn=v;save('settings');App.refresh()}`)}</div><div class="lbl">SEND TO CLAUDE (AUTO BNB)</div><span class="mu">On a tender tap <b>⚡ Send to Claude</b> → choose <b>Gmail</b> → To: <b>yourself</b> → Send. Then type <b>process</b> in the Claude chat. Claude reads the RFP, builds the Bid/No-Bid form with your rules, the pre-bid query letter for BID tenders, and saves the heads mail as a <b>Gmail draft</b>. Nothing is sent to anyone without you. CONDITIONAL waits for your OK, as you set.</span><span class="mu">Status: ${cOn()?'✅ ON: the ⚡ button shows on tender pages. Nothing runs by itself: after sending, type <b>process</b> in the Claude chat and the BNB, queries and draft mail get made.':'⛔ OFF: the ⚡ button is hidden and nothing is sent to Claude.'}</span></div>
 <div class="hud col"><div class="lbl">WHAT AUTOPILOT DID</div>${L.slice(0,25).map(x=>`<div class="mu" style="border-top:1px solid rgba(63,224,255,.12);padding:6px 0">${ago(x.at)} · ${esc(x.s)}</div>`).join('')||'<span class="mu">Nothing yet.</span>'}</div>`};
const _home=V.home;V.home=()=>{const h=_home();const L=(S.settings.apLog||[]).filter(x=>Date.now()-x.at<864e5);const card=`<div class="hud card row" onclick="App.go('autopilot')"><span>${ico('bolt','var(--or)')}</span><span style="flex:1;min-width:0"><b>Autopilot</b><div class="mu">${L.length?L.length+' action'+(L.length>1?'s':'')+' today · '+esc(L[0].s):'Watching your tenders'}</div></span><span class="tag ${S.settings.apMaster===false?'':'info'}">${S.settings.apMaster===false?'OFF':'ON'}</span></div>`;const i=h.indexOf('<div class="qa">');return i>0?h.slice(0,i)+card+h.slice(i):h+card};
const _mod=V.modules;V.modules=()=>_mod().replace('<div class="sec">FIND</div>',`<div class="sec">AUTOMATION</div><div class="grid2"><div class="hud card mod" onclick="App.go('autopilot')">${ico('bolt','var(--or)')}<b style="font-size:14px">Autopilot</b></div><div class="hud card mod" onclick="App.go('tasks')">${ico('task')}<b style="font-size:14px">Auto tasks</b><span class="cnt">${S.tasks.filter(x=>x.auto&&x.st!=='Done').length}</span></div></div><div class="sec">FIND</div>`);
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t||!cOn())return h;const b=`<button class="btn" style="background:linear-gradient(90deg,#3FE0FF,#FF8A3D)" onclick="toClaude('${esc(t.id)}')">⚡ SEND TO CLAUDE · AUTO BNB + PRE-BID + HEADS MAIL</button>${t.sentClaude?`<div class="mu">Sent to Claude ${ago(t.sentClaude)}. Check Gmail drafts for the result.</div>`:''}`;const i=h.indexOf('<div class="hud col"><div class="row"><span class="lbl">CLIENT CONTACT');return i>0?h.slice(0,i)+b+h.slice(i):h};
setInterval(()=>sweep(),6*3600*1000);
})();
