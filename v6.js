/* Bid Desk v6 — real daily loop: heads send / T247 → BNB → heads mail → daily portal round → update mails (Re: same thread) → heads say → act */
(function(){
const HEADS_DEF='';
const WHO=()=>(S.settings.headNames||'Head').split(',').map(x=>`<option>${esc(x.trim())}</option>`).join('');const heads=()=>S.settings.headsTo||HEADS_DEF;
const SIG_=()=>'\n\nRegards,\n'+(S.settings.mySig||'');
const short=t=>(t.short||t.name||'').replace(/\s+/g,' ').slice(0,60);
const subj=t=>t.subj||`${t.id}${t.t247?' | T247 '+t.t247:''} | ${short(t)} – Bid/No-Bid Review`;
const det=t=>[`- Tender ID: ${t.id}`,t.t247&&`- T247 ID: ${t.t247}`,t.client&&`- Authority: ${t.client}`,t.name&&`- Name of Work: ${t.name}`,t.qd&&`- Pre-bid query deadline: ${fmtD(t.qd)}`,t.pbm&&`- Pre-bid meeting: ${fmtD(t.pbm)}`,t.due&&`- Bid submission end date: ${fmtD(t.due)}`,t.emd&&`- EMD: ₹${(+t.emd).toLocaleString('en-IN')}`,t.value&&`- Estimated value: ₹${t.value} Cr`].filter(Boolean).join('\n');
const open=(to,s,b,t,what)=>{location.href=`mailto:${to}?subject=${encodeURIComponent(s)}&body=${encodeURIComponent(b)}`;if(t){touch(t,what);save('tenders')}};
const task=(t,title,dd,prio='High')=>{const k=t.id+'|'+title;if(S.tasks.some(x=>x.key===k&&x.st!=='Done'))return;S.tasks.unshift({id:uid(),key:k,title:title+': '+t.id,tid:t.id,owner:'Me',due:iso(Date.now()+dd*864e5),prio,st:'To do',auto:true});save('tasks')};
const today=iso(Date.now());

/* 1. Heads mail in his own format */
const _mail=window.mail;window.mail=function(t,kind){
 if(kind==='heads'){const pb=['BID','CONDITIONAL'].includes(t.verdict);if(!t.subj){t.subj=subj(t)}
  const b=`Namaste Team,\n\nPlease find attached the Bid/No-Bid form${pb?' and pre-bid queries':''} for the following tender for your review:\n\n${det(t)}\n\nVerdict: ${t.verdict||'—'}${t.reason?'\n'+t.reason:''}\n\nKindly review and confirm${pb?' so that the pre-bid queries can be submitted before '+fmtD(t.qd):''}.${SIG_()}`;
  if(!['With heads','Pre-bid','Bid prep','Submitted'].includes(t.stage))t.stage='With heads';t.sentHeads=today;return open(heads(),t.subj,b,t,'Heads mail drafted (BNB review)')}
 if(kind==='client'){const b=`Respected Sir/Madam,\n\nNascent Info Technologies Pvt. Ltd., Ahmedabad, is keen to participate in the tender for "${t.name||t.id}" (Tender ID ${t.id}). Please find attached our pre-bid queries in the prescribed format for your kind consideration.\n\nWe also request you to kindly share the link to join the pre-bid meeting${t.pbm?' scheduled on '+fmtD(t.pbm):''}.${SIG_()}\nMobile: ${S.settings.myPhone||''}\nE-mail: ${S.settings.myMail||''}`;
  return open(t.cemail||'',`Pre-Bid Queries – Tender ID ${t.id} – ${short(t)}`,b,t,'Pre-bid query mail to client drafted')}
 return _mail(t,kind)};

/* 2. Update mails (Re: same subject) */
const UPD={
 ext:['📅 Extended','Date extension',t=>`Namaste Team,\n\nPlease note that the bid submission deadline for the ${short(t)} tender (Tender ID: ${t.id}) has been extended. Revised schedule:\n\n${[t.qd&&'- Pre-bid query deadline: '+fmtD(t.qd),t.pbm&&'- Pre-bid meeting: '+fmtD(t.pbm),'- Bid submission end date: '+fmtD(t.due),t.open&&'- Technical bid opening: '+fmtD(t.open)].filter(Boolean).join('\n')}\n\nThere is no other change in the tender conditions.${SIG_()}`],
 corr:['📄 Corrigendum','Corrigendum',(t,u)=>`Namaste Team,\n\nPlease note that ${t.client||'the authority'} has issued ${u.no||'a corrigendum'}${u.on?' (dated '+fmtD(u.on)+')':''} for the ${short(t)} tender (Tender ID: ${t.id}).\n\nKey changes:\n${(u.note||'-').split('\n').map(x=>x.trim()&&('- '+x.replace(/^[-•]\s*/,''))).filter(Boolean).join('\n')}\n\n${u.aff?'As these changes affect our eligibility / bidding, please find attached the revised Bid/No-Bid form for your review.':'These changes do not affect our eligibility. Current schedule: bid submission end date '+fmtD(t.due)+'.'}${SIG_()}`],
 pbr:['💬 Pre-bid reply','Pre-bid response',(t,u)=>`Namaste Team,\n\n${t.client||'The authority'} has published the pre-bid response${u.no?' ('+u.no+')':''} for the ${short(t)} tender (Tender ID: ${t.id}).\n\nOur queries — outcome:\n${(u.note||'-').split('\n').map(x=>x.trim()&&('- '+x.replace(/^[-•]\s*/,''))).filter(Boolean).join('\n')}\n\n${u.aff?'Please find attached the revised Bid/No-Bid form based on the response.':'There is no change affecting our eligibility.'} Bid submission end date: ${fmtD(t.due)}.${SIG_()}`],
 meet:['📢 Meeting','Meeting notice',(t,u)=>`Namaste Team,\n\nPlease note that the ${u.no||'pre-bid meeting'} for the ${short(t)} tender (Tender ID: ${t.id}) is scheduled on ${fmtD(u.on)}${u.time?' at '+u.time:''}.${u.note?'\n\n'+u.note:''}\n\nKindly let me know who will attend.${SIG_()}`]};
window.Round={
 ok(id){const t=T(id);t.checked=today;touch(t,'Portal checked: no change');save('tenders');App.refresh();toast('Checked ✓')},
 open(id,k){const t=T(id);const[l,n]=UPD[k];const dt=(f,lab,v)=>`<label class="mu">${lab}</label><input type="date" id="u_${f}" value="${v||''}">`;
  sheet(`<b style="font-size:16px">${l} · ${esc(t.id)}</b><div class="mu">${esc(short(t))}</div>
  ${k==='ext'?dt('qd','Pre-bid query deadline',t.qd)+dt('pbm','Pre-bid meeting',t.pbm)+dt('due','Bid submission end date',t.due)+dt('open','Technical opening',t.open):''}
  ${k!=='ext'?`<label class="mu">${k==='meet'?'Meeting (e.g. Pre-bid meeting / Rescheduled meeting)':'Corrigendum / response no.'}</label><input id="u_no" placeholder="${k==='corr'?'Corrigendum-2':k==='pbr'?'Corrigendum-1 (pre-bid response)':'Pre-bid meeting'}">${dt('on',k==='meet'?'Date':'Dated','')}${k==='meet'?'<label class="mu">Time / link</label><input id="u_time" placeholder="12:30 PM · meet link">':''}
  <label class="mu">${k==='pbr'?'What they answered (one point per line)':k==='meet'?'Note (optional)':'What changed (one point per line)'}</label><textarea id="u_note" rows="5"></textarea>
  ${k==='meet'?'':`<div class="row"><span>Affects eligibility / bidding? (revise BNB)</span>${sw(false,"v=>window._aff=v")}</div>`}
  ${k==='corr'?dt('due','New bid end date (if changed)',t.due):''}`:''}
  <button class="btn" onclick="Round.go('${esc(id)}','${k}')">SAVE + DRAFT MAIL TO HEADS</button>`);window._aff=false},
 go(id,k){const t=T(id);const g=f=>document.getElementById('u_'+f)?.value||'';const u={no:g('no'),on:g('on'),time:g('time'),note:g('note'),aff:!!window._aff};
  ['qd','pbm','due','open'].forEach(f=>{const v=g(f);if(v)t[f]=v});
  if(k==='corr'||k==='pbr'){(t.corr=t.corr||[]).push({no:u.no,date:u.on||today,impact:u.aff?'eligibility':'none',note:u.note,done:!u.aff})}
  if(k==='meet'&&u.on)t.pbm=t.pbm||u.on;
  if(u.aff){task(t,'Revise BNB form ('+UPD[k][1]+')',1);t.verdictOld=t.verdict}
  if(k==='pbr')task(t,'Update BNB tracker with pre-bid outcome',1,'Normal');
  t.checked=today;closeSheet();
  open(heads(),'Re: '+subj(t),UPD[k][2](t,u),t,UPD[k][1]+' noted'+(u.no?' — '+u.no:''));App.refresh()}};

/* 3. Heads said */
const HS=[['go','✅ Go ahead / bid'],['q','📤 Send queries to client'],['rev','✏️ Revise queries / BNB'],['live','🔎 Check if still live'],['drop','⛔ Drop'],['other','💬 Other instruction']];
window.HeadsSaid={open(id){sheet(`<b style="font-size:16px">What heads said · ${esc(id)}</b><div class="row" style="flex-wrap:wrap;gap:6px">${HS.map(([k,l])=>`<button class="chip" id="hs_${k}" onclick="document.querySelectorAll('[id^=hs_]').forEach(e=>e.classList.remove('on'));this.classList.add('on');window._hs='${k}'">${l}</button>`).join('')}</div>
 <label class="mu">Who</label><select id="hs_who">${WHO()}</select>
 <label class="mu">How</label><select id="hs_via"><option>Mail</option><option>Verbal</option><option>Phone</option><option>Hangouts</option></select>
 <label class="mu">Instruction (their words)</label><textarea id="hs_note" rows="3" placeholder="their instruction"></textarea>
 <button class="btn" onclick="HeadsSaid.save('${esc(id)}')">SAVE + DO NEXT STEP</button>`);window._hs='other'},
 async save(id){const t=T(id);const k=window._hs||'other';const who=document.getElementById('hs_who').value,via=document.getElementById('hs_via').value,note=document.getElementById('hs_note').value.trim();
  (t.heads=t.heads||[]).push({at:Date.now(),k,who,via,note});const lab=HS.find(x=>x[0]===k)[1];touch(t,`${who} (${via}): ${lab}${note?' — '+note:''}`);
  if(k==='go'){t.headsOk=true;task(t,'Start bid preparation',1)}
  if(k==='q'){t.headsOk=true;task(t,'Send pre-bid queries to client',0);if(!['Pre-bid','Bid prep','Submitted'].includes(t.stage)){await save('tenders');closeSheet();await moveStage(id,'Pre-bid')}}
  if(k==='rev')task(t,'Revise as heads said'+(note?' ('+note.slice(0,40)+')':''),1);
  if(k==='live')task(t,'Check on portal if still live',0);
  if(k==='other'&&note)task(t,note.slice(0,70),1,'Normal');
  await save('tenders');closeSheet();if(k==='drop'){await moveStage(id,'Dropped')}App.refresh();toast('Saved. Next step added to tasks.')}};

/* 4. Tender from heads' mail */
TITLES.fromheads='From heads';
V.fromheads=()=>`<div class="aicard"><span class="lbl" style="color:#FFB08F">FROM HEADS' MAIL</span><div class="mu">A head sent you a tender? Copy the mail text, paste here. The app fills the tender and adds "check if live + make BNB".</div></div>
 <div class="hud col"><select id="fh_who">${WHO()}</select><textarea id="fh_txt" rows="10" placeholder="Paste the mail here"></textarea><button class="btn" onclick="FromHeads.go()">CREATE TENDER</button></div>`;
window.FromHeads={go(){const txt=document.getElementById('fh_txt').value;if(txt.trim().length<20)return toast('Paste the mail text first');const x=Smart.extract(txt);const who=document.getElementById('fh_who').value;
 const id=(x.id||txt.match(/GEM\/\d{4}\/B\/\d+|\d{4}_[A-Z]+_\d+_\d|Tender(?: No\.?| ID)?[:\s]+([\w\/-]{5,})/i)?.[0]||'NEW-'+Date.now().toString(36)).replace(/^Tender(?: No\.?| ID)?[:\s]+/i,'');
 const first=txt.split('\n').map(s=>s.trim()).filter(Boolean)[0]||'';const t=newT(id,{name:x.name||first.slice(0,90),client:x.client||'',emd:x.emd||'',value:x.value||'',due:x.due||'',qd:x.qd||'',pbm:x.pbm||'',src:'Heads: '+who,stage:'Screening'});
 S.tenders.unshift(t);touch(t,'Received from '+who);task(t,'Check if live + make BNB (sent by '+who+')',0);save('tenders');App.go('tender',t.id);toast('Tender created from '+who+"'s mail")}};

/* 5. Daily round screen */
TITLES.round='Daily round';
const roundList=()=>S.tenders.filter(t=>!t.archived&&LIVE.includes(t.stage)&&(t.stage!=='Submitted'||days(t.due)>=-2)).sort((a,b)=>(days(a.qd)??days(a.due)??999)-(days(b.qd)??days(b.due)??999));
V.round=()=>{const L=roundList();const done=L.filter(t=>t.checked===today).length;
 return `<div class="aicard"><span class="lbl" style="color:#FFB08F">DAILY PORTAL ROUND · ${done}/${L.length} CHECKED TODAY</span><div class="bar2"><i style="width:${L.length?done/L.length*100:0}%"></i></div><div class="mu">Open the portal, then tap what you found. The app updates the dates and drafts the "Re:" mail to the heads in your usual words.</div></div>
 ${L.map(t=>{const c=t.checked===today;const d=days(t.due);return `<div class="hud card col" style="${c?'opacity:.55':''}"><div class="row"><b style="flex:1;min-width:0" onclick="App.go('tender','${esc(t.id)}')">${esc(t.id)}</b><span class="tag ${d!==null&&d<=3?'bad':''}">${d===null?'—':d<0?'closed':d+'d'}</span>${c?'<span class="tag ok">✓</span>':''}</div>
 <div class="mu">${esc(short(t))} · ${esc(t.stage)}${t.qd&&days(t.qd)>=0?' · queries '+fmtD(t.qd):''} · closes ${fmtD(t.due)}</div>
 <div class="row" style="flex-wrap:wrap;gap:6px;justify-content:flex-start">${t.portal?`<a class="chip" href="${esc(/^https?:/.test(t.portal)?t.portal:'https://'+t.portal)}" target="_blank" rel="noopener">🌐 Portal</a>`:`<button class="chip" onclick="App.edit('${esc(t.id)}')">+ portal link</button>`}<button class="chip" onclick="Round.ok('${esc(t.id)}')">✔ No change</button>${Object.entries(UPD).map(([k,[l]])=>`<button class="chip" onclick="Round.open('${esc(t.id)}','${k}')">${l}</button>`).join('')}<button class="chip" onclick="HeadsSaid.open('${esc(t.id)}')">🗣 Heads said</button></div></div>`}).join('')||'<div class="hud mu">No live tenders.</div>'}`};

/* 6. Hooks: home, modules, tender page, alerts, settings */
const _home=V.home;V.home=()=>{const h=_home();const L=roundList();const done=L.filter(t=>t.checked===today).length;const card=`<div class="hud card row" onclick="App.go('round')"><span style="font-size:22px">🌐</span><span style="flex:1;min-width:0"><b>Daily portal round</b><div class="mu">${done}/${L.length} checked today${L.length-done?' · '+(L.length-done)+' left':' · all done ✓'}</div></span><span class="tag ${done<L.length?'warn':'ok'}">${done<L.length?'GO':'DONE'}</span></div><div class="hud card row" onclick="App.go('fromheads')"><span style="font-size:22px">📨</span><span style="flex:1"><b>Tender from heads' mail</b><div class="mu">Paste → tender + tasks</div></span></div>`;const i=h.indexOf('<div class="qa">');return i>0?h.slice(0,i)+card+h.slice(i):card+h};
const _mod=V.modules;V.modules=()=>_mod().replace('<div class="sec">AUTOMATION</div><div class="grid2">',`<div class="sec">AUTOMATION</div><div class="grid2"><div class="hud card mod" onclick="App.go('round')"><span style="font-size:20px">🌐</span><b style="font-size:14px">Daily round</b></div><div class="hud card mod" onclick="App.go('fromheads')"><span style="font-size:20px">📨</span><b style="font-size:14px">From heads</b></div>`);
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t)return h;const H=(t.heads||[]).slice(-3).reverse();
 const blk=`<div class="hud col"><div class="lbl">MY DAILY WORK ON THIS TENDER</div><div class="row" style="flex-wrap:wrap;gap:6px;justify-content:flex-start"><button class="chip" onclick="mail(T('${esc(id)}'),'heads')">✉ BNB mail to heads</button><button class="chip" onclick="HeadsSaid.open('${esc(id)}')">🗣 Heads said</button>${Object.entries(UPD).map(([k,[l]])=>`<button class="chip" onclick="Round.open('${esc(id)}','${k}')">${l}</button>`).join('')}<button class="chip" onclick="mail(T('${esc(id)}'),'client')">📤 Queries to client</button></div>
 <div class="mu">Mail subject: ${esc(subj(t))}</div>${H.map(x=>`<div class="mu">🗣 ${ago(x.at)} · ${esc(x.who)} (${esc(x.via)}): ${esc((HS.find(y=>y[0]===x.k)||['',''])[1])}${x.note?' — '+esc(x.note):''}</div>`).join('')}</div>`;
 const i=h.indexOf('<div class="hud col"><div class="row"><span class="lbl">CLIENT CONTACT');return i>0?h.slice(0,i)+blk+h.slice(i):h+blk};
const _al=window.alerts;if(_al)window.alerts=function(){const a=_al();const L=roundList();const left=L.filter(t=>t.checked!==today).length;const hr=new Date().getHours();if(left&&hr>=11){const f=L.find(t=>t.checked!==today);a.unshift({lvl:'amber',text:`Daily portal round: ${left} tender${left>1?'s':''} not checked today (Home → Daily round)`,tid:f.id,k:'round'})}
 S.tenders.filter(t=>t.stage==='With heads'&&t.sentHeads&&days(t.sentHeads)<=-2&&!t.headsOk).forEach(t=>a.push({lvl:'amber',text:`No reply from heads for 2+ days: ${t.id}. Follow up or tap "Heads said"`,tid:t.id,k:'nohead'}));return a};
const _set=V.settings;V.settings=()=>_set()+`<div class="hud col"><div class="lbl">MY MAILS</div><label class="mu">Heads (To:) for BNB and update mails</label><input value="${esc(heads())}" onchange="S.settings.headsTo=this.value.trim();save('settings')"><label class="mu">Heads names (comma separated)</label><input value="${esc(S.settings.headNames||'')}" onchange="S.settings.headNames=this.value.trim();save('settings')"><label class="mu">My signature (name, designation, company)</label><textarea rows="3" onchange="S.settings.mySig=this.value;save('settings')">${esc(S.settings.mySig||'')}</textarea><label class="mu">My e-mail</label><input value="${esc(S.settings.myMail||'')}" onchange="S.settings.myMail=this.value.trim();save('settings')"><label class="mu">My mobile (for client query mail)</label><input value="${esc(S.settings.myPhone||'')}" onchange="S.settings.myPhone=this.value.trim();save('settings')"></div>`;
})();
/* private settings file loader (kind: bd-settings) */
(function(){const _sd=Imp.seed.bind(Imp);Imp.seed=async function(force,file){try{const d=JSON.parse(await file.text());if(d&&d.kind==='bd-settings'){Object.assign(S.settings,d.settings||{});await save('settings');toast('Your mail settings are loaded ✓');return App.refresh()}}catch(e){}return _sd(force,file)}})();
