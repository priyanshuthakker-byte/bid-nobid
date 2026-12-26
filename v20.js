/* Bid Desk v20 — brain + strategy: learn from heads' edits · learn from win/loss · competitor log · priority + partner */
(function(){
const lc=s=>String(s||'').toLowerCase();const W=s=>new Set(lc(s).replace(/[^a-z0-9 ]/g,' ').split(/\s+/).filter(w=>w.length>3));
const jac=(a,b)=>{let i=0;a.forEach(x=>{if(b.has(x))i++});return i/((a.size+b.size-i)||1)};
const norm=s=>String(s||'').replace(/\s+/g,' ').trim();
/* ===== 1. LEARN FROM HEADS' EDITS ===== */
async function zip(){if(window.JSZip)return JSZip;await new Promise((r,j)=>{const s=document.createElement('script');s.src='jszip.min.js';s.onload=r;s.onerror=j;document.head.appendChild(s)});return JSZip}
async function docxText(blob){const Z=await zip();const z=await Z.loadAsync(blob);const x=await z.file('word/document.xml').async('string');
 return x.split(/<\/w:p>/).map(p=>p.replace(/<w:tab\/>/g,' ').replace(/<w:br\/>/g,' ').replace(/<[^>]+>/g,'').replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&apos;/g,"'")).map(norm).filter(Boolean)}
const sents=P=>P.flatMap(p=>p.split(/(?<=[.?!])\s+(?=[A-Z(])/)).map(norm).filter(s=>s.length>=25);
function pairDiff(a,b){/* common prefix / suffix → changed middle */let i=0;while(i<a.length&&i<b.length&&a[i]===b[i])i++;let j=0;while(j<a.length-i&&j<b.length-i&&a[a.length-1-j]===b[b.length-1-j])j++;
 const back=s=>s.replace(/^\S*?(\s|$)/,'');let f=a.slice(i,a.length-j),t=b.slice(i,b.length-j);/* widen to whole words */
 const s0=a.slice(0,i).match(/\S*$/)[0];const e0=a.slice(a.length-j).match(/^\S*/)[0];f=s0+f+e0;t=s0+t+e0;return{f:norm(f),t:norm(t)}}
function learnEdits(appP,headP,tid){const A=sents(appP),H=sents(headP);const Hs=new Set(H),As=new Set(A);const R=S.settings.edits=S.settings.edits||{rep:[],phr:{},add:[],n:0};let rep=0,del=0,add=0,ph=0;const seenP=new Set();
 const freeH=H.filter(s=>!As.has(s));
 A.filter(s=>!Hs.has(s)).forEach(s=>{const ws=W(s);let best=null,bs=0;freeH.forEach(h=>{const j=jac(ws,W(h));if(j>bs){bs=j;best=h}});
  if(best&&bs>=.35){if(!R.rep.some(r=>r.f===s))R.rep.push({f:s,t:best,tid,at:Date.now()});rep++;freeH.splice(freeH.indexOf(best),1);
   const d=pairDiff(s,best);if(d.f.length>=4&&d.f.length<=80&&!/\d{3,}/.test(d.f+d.t)&&d.f!==d.t){const k=d.f+'→'+d.t;if(!seenP.has(k)){seenP.add(k);R.phr[k]=(R.phr[k]||0)+1;ph++}}}
  else{if(!R.rep.some(r=>r.f===s))R.rep.push({f:s,t:'',tid,at:Date.now()});del++}});
 freeH.forEach(h=>{if(!R.add.some(a=>a.t===h))R.add.push({t:h,tid,at:Date.now()});add++});
 R.rep=R.rep.slice(-400);R.add=R.add.slice(-200);R.n++;save('settings');return{rep,del,add,ph}}
/* apply learned edits to every string the brain is about to write */
function applyStr(s){if(typeof s!=='string'||s.length<4)return s;const R=S.settings.edits;if(!R)return s;let o=s;
 R.rep.forEach(r=>{if(r.off)return;if(o.includes(r.f))o=o.split(r.f).join(r.t)});
 Object.entries(R.phr).forEach(([k,c])=>{if(c<2||R.phrOff?.[k])return;const[f,t]=k.split('→');if(f&&o.includes(f))o=o.split(f).join(t)});return o.replace(/\s{2,}/g,' ')}
const deepA=v=>Array.isArray(v)?v.map(deepA).filter(x=>x!==''):v&&typeof v==='object'?Object.fromEntries(Object.entries(v).map(([k,x])=>[k,deepA(x)])):applyStr(v);
window.BrainHook=(name,D)=>S.settings.edits&&S.settings.editsOn!==false?deepA(D):D;
window.HeadsEdit={async load(id,files){const t=T(id);const f=[...files].find(x=>/\.docx$/i.test(x.name));if(!f)return toast('Pick the corrected Word file (.docx).');
  const kind=/^BNB/i.test(f.name)||/bid ?\/? ?no.?bid/i.test(f.name)?'BNB':'PBQ';const mine=(t.files||[]).filter(x=>new RegExp('^'+kind+'_').test(x.name)).slice(-1)[0];
  if(!mine)return toast(`No app-made ${kind} on this tender to compare with. Make it with 🧠 first.`,6000);
  busy('Comparing with the corrected file…');try{const a=await docxText(await DB.get('files',mine.fid));const h=await docxText(f);const r=learnEdits(a,h,id);
   await App.addFiles(id,[new File([f],kind+'_HeadsCorrected_'+f.name,{type:f.type})]);await saveT(t,`Learned from heads' corrected ${kind}: ${r.rep} changed, ${r.del} removed, ${r.add} added lines`);
   busy.done(`Learned ${r.rep+r.del} edits`);setTimeout(()=>sheet(`<b style="font-size:16px">🎓 Learned from the corrected ${kind}</b><div class="ft"><span class="ok">✎ ${r.rep} lines reworded</span><span class="bad">✗ ${r.del} lines removed</span><span class="info">＋ ${r.add} lines added</span></div><div class="mu">From now on the offline brain writes the reworded / removed lines the way the heads corrected them. Words changed the same way twice become a standing rule. See or switch off any rule in 🧠 Self-learning.</div><button class="btn" onclick="closeSheet();App.go('learn')">SEE RULES</button>`),700)}catch(e){busy.off();toast('Could not read: '+e.message,6000)}},
 del(i){S.settings.edits.rep.splice(i,1);save('settings');App.refresh()},
 phrOff(k){const R=S.settings.edits;R.phrOff=R.phrOff||{};R.phrOff[k]=!R.phrOff[k];save('settings');App.refresh()},
 toggle(){S.settings.editsOn=S.settings.editsOn===false;save('settings');App.refresh()}};
const _lr=V.learn;V.learn=(...a)=>{const R=S.settings.edits;const on=S.settings.editsOn!==false;const P=R?Object.entries(R.phr).filter(([,c])=>c>=2):[];
 return `<div class="hud col"><div class="row" style="justify-content:space-between"><b>🎓 Learned from heads' corrections</b><button class="chip" onclick="HeadsEdit.toggle()">${on?'ON':'OFF'}</button></div>
 <div class="mu">On a tender, tap <b>Load heads' corrected file</b> and pick the Word file your heads or reviewer corrected. The app compares it with its own copy and writes that way next time.</div>
 ${R?`<div class="ft"><span class="info">${R.n} file${R.n>1?'s':''} learned</span><span class="ok">${R.rep.filter(r=>r.t).length} rewordings</span><span class="bad">${R.rep.filter(r=>!r.t).length} removals</span><span class="warn">${P.length} standing word rules</span></div>
 ${P.map(([k,c])=>{const[f,t]=k.split('→');return`<div class="row" style="border-top:1px solid var(--line);padding:6px 0;font-size:12.5px"><span style="flex:1"><s class="mu">${esc(f)}</s> → <b>${esc(t||'(removed)')}</b> <span class="mu">×${c}</span></span><button class="chip" onclick="HeadsEdit.phrOff('${esc(k).replace(/'/g,"\\'")}')">${R.phrOff?.[k]?'off':'on'}</button></div>`}).join('')}
 ${R.rep.slice(-8).reverse().map((r,i)=>`<div style="border-top:1px solid var(--line);padding:6px 0;font-size:12px"><s class="mu">${esc(r.f.slice(0,140))}</s><br>${r.t?'→ <b>'+esc(r.t.slice(0,160))+'</b>':'<span style="color:var(--rd)">removed</span>'} <button class="chip" style="float:right" onclick="HeadsEdit.del(${R.rep.length-1-i})">✕</button></div>`).join('')}`:'<div class="mu">Nothing learned yet.</div>'}</div>`+_lr(...a)};
/* ===== 2. LEARN FROM WIN / LOSS + 3. COMPETITORS ===== */
if(typeof RF!=='undefined'&&!RF.some(r=>r[0]==='whyk')){RF.splice(RF.length-1,0,['whyk','Main reason','select',['','Price (we were not L1)','Technical marks low','Not qualified / rejected','Best price (we were L1)','Best technical','Only qualified bidder','Cancelled / re-tendered','Other']],['bidders','All bidders (one per line: Name - price)','area'])}
const num=s=>{const m=String(s||'').replace(/,/g,'').match(/(\d+(\.\d+)?)\s*(cr|crore|l|lac|lakh)?/i);if(!m)return null;let v=+m[1];const u=lc(m[3]||'');if(/^cr/.test(u))v*=1e7;else if(/^l/.test(u))v*=1e5;return v};
function bidders(t){const r=t.result||{};const L=[];String(r.bidders||'').split(/\n+/).forEach(l=>{l=norm(l.replace(/^\s*(\d+[.)]|L\d+[:.-]?)\s*/i,''));if(!l)return;const m=l.match(/^(.+?)[\s:–—-]+(₹|rs\.?|inr)?\s*([\d,]+(\.\d+)?\s*(cr|crore|lakh|lac|l)?)\s*$/i);L.push({name:norm(m?m[1]:l),price:m?num(m[3]):null})});
 if(r.l1&&!L.some(b=>lc(b.name)===lc(r.l1)))L.unshift({name:norm(r.l1),price:+r.l1p||null});return L.filter(b=>!/nascent/i.test(b.name))}
const key=n=>lc(n).replace(/\b(pvt|private|ltd|limited|llp|inc|india|the|and|technologies|technology|solutions|services|infotech|info|systems|consultants?|&)\b/g,'').replace(/[^a-z0-9]/g,'');
window.rivals=()=>{const M={};S.tenders.forEach(t=>{const B=bidders(t);B.forEach(b=>{const k=key(b.name);if(!k)return;const m=M[k]=M[k]||{name:b.name,n:0,won:0,clients:new Set(),tids:[],diff:[]};m.n++;m.clients.add(t.client||'');m.tids.push(t.id);
 if(lc(t.result?.l1)&&key(t.result.l1)===k)m.won++;if(b.price&&+t.result?.ourp)m.diff.push((b.price-+t.result.ourp)/+t.result.ourp*100)})});return Object.values(M).sort((a,b)=>b.n-a.n)};
const closed=()=>S.tenders.filter(t=>t.stage==='Won'||t.stage==='Lost');
function alike(t){const w=W(t.name+' '+(t.cat||''));return closed().filter(o=>o.id!==t.id&&((o.client&&o.client===t.client)||jac(w,W(o.name+' '+(o.cat||'')))>=.3))}
function rivalsFor(t){const A=alike(t);const c={};A.forEach(o=>bidders(o).forEach(b=>{const k=key(b.name);if(!k)return;c[k]=c[k]||{name:b.name,n:0,won:0};c[k].n++;if(key(o.result?.l1||'')===k)c[k].won++}));return Object.values(c).sort((a,b)=>b.won-a.won||b.n-a.n).slice(0,4)}
window.rivalsFor=rivalsFor;
const _fit=window.FIT;window.FIT=function(t){const r=_fit(t);if(!r||t.stage==='Won'||t.stage==='Lost')return r;const A=alike(t);
 if(A.length>=2){const w=A.filter(o=>o.stage==='Won').length;const rate=w/A.length;r.tags.push({k:rate>=.5?'ok':rate<.25?'bad':'info',t:`🏆 Won ${w}/${A.length} alike`});r.win=Math.max(2,Math.min(92,Math.round(r.win*.7+rate*100*.3)));r.learnedWin=1}
 const pr=A.filter(o=>/^Price/.test(o.result?.whyk||'')||/price|l1|rate|cost/i.test(o.result?.reason||'')&&o.stage==='Lost').length;if(pr)r.tags.push({k:'warn',t:`💰 Lost on price ${pr}× here`});
 const tq=A.filter(o=>/^Technical/.test(o.result?.whyk||'')).length;if(tq)r.tags.push({k:'warn',t:`📝 Tech marks lost ${tq}×`});
 const R=rivalsFor(t).filter(x=>x.won);if(R[0])r.tags.push({k:'info',t:`🥊 ${R[0].name.split(' ').slice(0,2).join(' ')} won ${R[0].won}×`});return r};
const _mv=window.moveStage;window.moveStage=function(id,s){const t=T(id);const had=t&&(t.result?.l1||t.result?.date);const r=_mv.apply(this,arguments);
 if((s==='Won'||s==='Lost')&&t&&!had&&!window._inRes){setTimeout(()=>{LS.tab='Result';App.go('tender',id);toast('Record the result: who won, at what price and why. The app learns from it for similar tenders.',6000)},400)}return r};
const _sr=App.saveRes;App.saveRes=async function(...a){window._inRes=1;try{return await _sr.apply(this,a)}finally{window._inRes=0}};
V.rivals=()=>{const R=rivals();return `<div class="mu">Built from the Result tab of each tender (L1 bidder, prices and all bidders). The more results you record, the sharper the win chance and rival tags get.</div>
 ${R.length?R.map(r=>`<div class="hud col" style="padding:12px"><div class="row" style="justify-content:space-between"><b>${esc(r.name)}</b><span class="tag ${r.won?'bad':'info'}">${r.won} won / ${r.n} met</span></div><div class="mu" style="font-size:12px">${[...r.clients].filter(Boolean).slice(0,4).map(esc).join(' · ')}</div>${r.diff.length?`<div class="mu" style="font-size:12px">Usually ${(r.diff.reduce((a,b)=>a+b,0)/r.diff.length).toFixed(1)}% vs our price</div>`:''}<div class="ft">${r.tids.slice(0,5).map(x=>`<span class="info" onclick="App.go('tender','${esc(x)}')">${esc(x)}</span>`).join('')}</div></div>`).join(''):'<div class="hud mu">No competitors yet. On a Won / Lost tender, open the Result tab and fill L1 bidder and All bidders.</div>'}`};
if(typeof TITLES!=='undefined'){TITLES.rivals='Competitors';TITLES.today='Today'}
/* ===== 4. PRIORITY + NEXT ACTION + PARTNER ===== */
const NEX=t=>{const id=esc(t.id),s=t.stage;const hasB=(t.files||[]).some(f=>/^BNB_/.test(f.name));
 if(/Screening|NEW/.test(s||'Screening')&&!hasB)return{t:'🧠 Make BNB',go:window.Brain&&Brain.get()?`BrainMake('${id}')`:`App.go('tender','${id}')`};
 if(s==='Decided'||(s==='Screening'&&hasB))return{t:'✉ Mail BNB to heads',go:`mail(T('${id}'),'heads')`};
 if(s==='With heads')return{t:'🗣 Record what heads said',go:window.HeadsSaid?`HeadsSaid.open('${id}')`:`App.go('tender','${id}')`};
 if(s==='Pre-bid')return{t:(t.queries||[]).some(q=>q.st==='Sent')?'💬 Check pre-bid reply':'✉ Send pre-bid queries',go:(t.queries||[]).some(q=>q.st==='Sent')&&window.checkResp?`checkResp('${id}')`:`LS.tab='Pre-bid';App.go('tender','${id}')`};
 if(s==='Bid prep')return{t:'✅ Submission checklist',go:`App.go('tender','${id}')`};
 if(s==='Submitted')return{t:'🏁 Record result',go:`LS.tab='Result';App.go('tender','${id}')`};return{t:'Open',go:`App.go('tender','${id}')`}};
window.NEXT=NEX;
function nearest(t){const c=[['Queries',days(t.qd)],['Pre-bid meeting',days(t.pbm)],['Closes',days(t.due)]].filter(x=>x[1]!==null&&x[1]>=0).sort((a,b)=>a[1]-b[1]);return c[0]||null}
window.PRI=t=>{if(t.archived||!LIVE.includes(t.stage)||t.stage==='Submitted'||t.verdict==='NO-BID'||t.skipped)return null;const n=nearest(t);if(!n&&days(t.due)!==null)return null;const f=window.FIT?FIT(t):{win:30};
 const u=!n?4:n[1]<=1?32:n[1]<=3?26:n[1]<=7?16:n[1]<=14?8:3;const v=Math.min(+t.value||0,50)/50*18;const st=t.stage==='With heads'?6:t.stage==='Bid prep'?8:0;
 return{s:Math.round(f.win*.45+u+v+st),n,win:f.win}};
function partnerFor(t){const P=S.partners||[];const f=window.FIT?FIT(t):{tags:[]};const lack=f.tags.filter(x=>x.k==='bad'||x.k==='warn').map(x=>x.t).join(' ');const need=/JV|turnover|similar|experience|staff|cert|net worth/i.test(lack);if(!need)return{lack:'',P:[]};
 const tw=W([t.name,t.cat,lack,(t.rfpText||'').slice(0,3000)].join(' '));const sc=P.map(p=>{let s=jac(tw,W([p.strength,p.past,p.name].join(' ')))*10;if(/JV/.test(lack)&&/lead|consortium|jv/i.test(p.type||''))s+=2;if(/past/i.test(p.past||'')||p.past)s+=.5;if(p.mou==='Signed')s+=.5;return{p,s}}).filter(x=>x.s>.6).sort((a,b)=>b.s-a.s).slice(0,2);return{lack,P:sc}}
window.partnerFor=partnerFor;
const css=document.createElement('style');css.textContent=`.pri{display:flex;gap:10px;align-items:center;padding:10px 0;border-top:1px solid var(--line)}.pri:first-of-type{border-top:none}.pri .rk{width:28px;height:28px;border-radius:10px;display:grid;place-items:center;font:800 13px Inter;background:linear-gradient(135deg,#43E0FF,#7C5CFF);color:#04121c;flex:none}.pri .bd{flex:1;min-width:0}.pri .bd b{display:block;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pri .bd small{color:var(--mu);font-size:11.5px}.pri .ac{flex:none;font:700 12px Inter;padding:9px 11px;border-radius:12px;background:rgba(67,224,255,.14);border:1px solid rgba(67,224,255,.35);color:var(--tx);white-space:nowrap}`;document.head.appendChild(css);
window.top3=()=>S.tenders.map(t=>({t,p:PRI(t)})).filter(x=>x.p).sort((a,b)=>b.p.s-a.p.s);
const _home=V.home;V.home=(...a)=>{const h=_home(...a);const L=top3().slice(0,3);if(!L.length)return h;
 const card=`<div class="hud" style="padding:14px 16px"><div class="row" style="justify-content:space-between"><span class="lbl">🎯 Do these ${L.length} today</span><span class="mu" style="font-size:12px" onclick="App.go('today')">All ›</span></div>${L.map(({t,p},i)=>{const x=NEX(t);return`<div class="pri"><span class="rk">${i+1}</span><span class="bd" onclick="App.go('tender','${esc(t.id)}')"><b>${esc(t.short||t.name||t.id)}</b><small>${p.n?esc(p.n[0])+' '+(p.n[1]===0?'today':'in '+p.n[1]+'d')+' · ':''}win ${p.win}%${t.value?' · ₹'+(+t.value).toFixed(1)+' Cr':''}</small></span><button class="ac" onclick="${x.go}">${esc(x.t)}</button></div>`}).join('')}</div>`;
 const i=h.indexOf('<div class="bento">');return i>0?h.slice(0,i)+card+h.slice(i):card+h};
const _ten=V.tender;V.tender=id=>{let h=_ten(id);const t=T(id);if(!t)return h;const R=rivalsFor(t);const pf=partnerFor(t);
 const hasMine=(t.files||[]).some(f=>/^(BNB|PBQ)_/.test(f.name)&&!/HeadsCorrected/.test(f.name));
 const blk=`<div class="hud col" data-acc="🤝 Strategy: rivals · partner · heads' edits">
 ${R.length?`<div class="lbl">USUAL RIVALS ON ALIKE TENDERS</div><div class="ft">${R.map(r=>`<span class="${r.won?'bad':'info'}">${esc(r.name)}${r.won?' · won '+r.won:''}</span>`).join('')}</div>`:'<div class="mu" style="font-size:12.5px">No rival data yet for this kind of tender. Record results on Won / Lost tenders to build it.</div>'}
 ${pf.lack?`<div class="lbl" style="margin-top:10px">PARTNER IDEA FOR THE GAPS</div>${pf.P.length?pf.P.map(({p})=>`<div style="font-size:13px;padding:4px 0">🤝 <b>${esc(p.name)}</b> <span class="mu">${esc(p.type||'')}${p.strength?' · '+esc(p.strength.slice(0,90)):''}</span></div>`).join(''):`<div class="mu" style="font-size:12.5px">No matching partner saved. Add firms and their strengths in <a onclick="App.go('partners')" style="color:var(--cy)">Partners</a>.</div>`}<div class="mu" style="font-size:11.5px">Gaps: ${esc(pf.lack.slice(0,120))}</div>`:''}
 ${hasMine?`<div class="lbl" style="margin-top:10px">HEADS CORRECTED THE BNB / PRE-BID?</div><label class="chip" style="display:inline-block">🎓 Load heads' corrected file<input type="file" accept=".docx" class="hide" onchange="HeadsEdit.load('${esc(id)}',this.files)"></label>`:''}</div>`;return h+blk};
/* modules entries */
const _mods=V.modules;V.modules=(...a)=>_mods(...a).replace('<div class="sec">AUTOMATION</div><div class="grid2">',`<div class="sec">AUTOMATION</div><div class="grid2"><div class="hud card mod" onclick="App.go('today')"><span style="font-size:20px">🎯</span><b style="font-size:14px">Today</b><span class="cnt">${top3().length}</span></div><div class="hud card mod" onclick="App.go('rivals')"><span style="font-size:20px">🥊</span><b style="font-size:14px">Competitors</b><span class="cnt">${rivals().length}</span></div>`);
})();
