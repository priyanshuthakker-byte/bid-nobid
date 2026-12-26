/* Bid Desk v15 — NEW LOOK: 2026 "liquid glass" + bento dashboard, one clean Home, modern nav, consistent type & spacing */
(function(){
const css=`
:root{--bg:#060A12;--card:rgba(255,255,255,.045);--card2:rgba(255,255,255,.075);--line:rgba(255,255,255,.08);--tx:#EEF4FF;--mu:#8C9DB6;--cy:#43E0FF;--vi:#8E7CFF;--or:#FF9A4D;--ok:#3DDC97;--am:#FFC857;--bad:#FF5C7A;--r:22px}
html,body{background:var(--bg)!important}
body{font-family:Inter,"SF Pro Display",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif!important;color:var(--tx);letter-spacing:-.005em;background:
 radial-gradient(900px 500px at 110% -10%,rgba(142,124,255,.18),transparent 60%),
 radial-gradient(700px 500px at -20% 10%,rgba(67,224,255,.13),transparent 60%),
 radial-gradient(600px 400px at 50% 120%,rgba(255,154,77,.08),transparent 60%),var(--bg)!important;background-attachment:fixed!important}
#scan,body:before{display:none!important}
*{-webkit-tap-highlight-color:transparent}
/* header */
#top{position:sticky;top:0;z-index:20;background:linear-gradient(var(--bg) 40%,rgba(6,10,18,.0))!important;backdrop-filter:blur(14px);border:none!important;padding:12px 16px 10px!important;box-shadow:none!important}
#crumb{font:600 11px/1 Inter,system-ui!important;letter-spacing:.14em!important;color:var(--mu)!important;text-transform:uppercase}
#title{font:700 26px/1.15 Inter,system-ui!important;letter-spacing:-.02em!important;color:var(--tx)!important;text-shadow:none!important}
.ib,#hamb,#back,#rfb{width:40px!important;height:40px!important;border-radius:14px!important;background:var(--card)!important;border:1px solid var(--line)!important;color:var(--tx)!important;box-shadow:none!important;font-size:17px!important;display:grid;place-items:center}
.badge{background:var(--or)!important;color:#1b0f04!important;font:700 10px Inter,system-ui!important;border:2px solid var(--bg)}
/* cards: liquid glass */
.hud,.card,.aicard{background:var(--card)!important;border:1px solid var(--line)!important;border-radius:var(--r)!important;box-shadow:0 1px 0 rgba(255,255,255,.05) inset,0 10px 30px rgba(0,0,0,.25)!important;backdrop-filter:blur(18px) saturate(140%);-webkit-backdrop-filter:blur(18px) saturate(140%)}
.hud:before,.hud:after,.card:before,.card:after{display:none!important}
.aicard{background:linear-gradient(135deg,rgba(67,224,255,.10),rgba(142,124,255,.10))!important}
.lbl{font:600 11px/1.2 Inter,system-ui!important;letter-spacing:.12em!important;color:var(--mu)!important;text-transform:uppercase}
.sec{font:700 12px/1 Inter,system-ui!important;letter-spacing:.12em!important;color:var(--mu)!important;margin:18px 4px 8px!important}
.mu{color:var(--mu)!important}
/* buttons & chips */
.btn{border-radius:16px!important;font:650 14px/1 Inter,system-ui!important;letter-spacing:.01em!important;text-transform:none!important;background:linear-gradient(135deg,var(--cy),#7AB8FF)!important;color:#04121c!important;border:none!important;box-shadow:0 8px 24px rgba(67,224,255,.25)!important;padding:14px 16px!important}
.btn.btn2,.btn2{background:var(--card2)!important;color:var(--tx)!important;box-shadow:none!important;border:1px solid var(--line)!important}
.chip{border-radius:999px!important;background:var(--card)!important;border:1px solid var(--line)!important;color:var(--tx)!important;font:550 13px/1 Inter,system-ui!important;padding:9px 13px!important;white-space:nowrap}
.chip.on,.chip[aria-pressed=true]{background:rgba(67,224,255,.16)!important;border-color:rgba(67,224,255,.5)!important;color:var(--cy)!important}
.chips,.row.chips{flex-wrap:nowrap!important;overflow-x:auto;scrollbar-width:none}.chips::-webkit-scrollbar{display:none}
.tag{border-radius:999px!important;font:650 10.5px/1 Inter,system-ui!important;letter-spacing:.04em!important;padding:5px 8px!important;border:none!important;background:rgba(255,255,255,.08)!important;color:var(--tx)!important;text-transform:uppercase}
.tag.ok{background:rgba(61,220,151,.16)!important;color:var(--ok)!important}.tag.warn{background:rgba(255,200,87,.16)!important;color:var(--am)!important}.tag.bad{background:rgba(255,92,122,.16)!important;color:var(--bad)!important}.tag.info{background:rgba(67,224,255,.16)!important;color:var(--cy)!important}
input,select,textarea{background:rgba(255,255,255,.05)!important;border:1px solid var(--line)!important;border-radius:14px!important;color:var(--tx)!important;font:500 15px Inter,system-ui!important}
input:focus,select:focus,textarea:focus{outline:none!important;border-color:rgba(67,224,255,.6)!important;box-shadow:0 0 0 4px rgba(67,224,255,.12)!important}
/* swipe hints only while swiping */
.swipe-bg{opacity:0!important;transition:opacity .15s}.swiping .swipe-bg,.swipe-bg.show{opacity:1!important}
/* toast */
#toast{left:16px!important;right:16px!important;bottom:96px!important;border-radius:18px!important;padding:12px 14px!important;font:500 14px/1.35 Inter,system-ui!important;background:rgba(20,28,42,.92)!important;border:1px solid var(--line)!important;box-shadow:0 14px 40px rgba(0,0,0,.45)!important}
#toast .lbl{display:none}
/* bottom nav */
#nav{background:rgba(10,15,25,.72)!important;backdrop-filter:blur(22px) saturate(160%);-webkit-backdrop-filter:blur(22px) saturate(160%);border:1px solid var(--line)!important;border-radius:26px!important;left:12px!important;right:12px!important;bottom:12px!important;height:68px!important;box-shadow:0 18px 50px rgba(0,0,0,.5)!important;padding:0 6px!important}
#nav button{font:600 10.5px/1 Inter,system-ui!important;letter-spacing:.02em!important;color:var(--mu)!important;display:flex;flex-direction:column;align-items:center;gap:5px;background:none!important;border:none!important;text-transform:none!important}
#nav button .ni{font-size:19px;line-height:1;filter:grayscale(1) opacity(.8)}
#nav button.on{color:var(--tx)!important}#nav button.on .ni{filter:none}
#nav .mic{width:54px!important;height:54px!important;border-radius:20px!important;background:linear-gradient(135deg,var(--cy),var(--vi))!important;box-shadow:0 10px 28px rgba(67,224,255,.35)!important;color:#fff!important;font-size:22px!important;transform:translateY(-14px)}
#navpill{display:none!important}
main#view{padding:6px 16px 110px!important;max-width:820px;margin:0 auto}
/* ---- new home ---- */
.h-hero{display:flex;align-items:center;gap:14px;margin:4px 2px 14px}
.h-orb{width:54px;height:54px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff 0,#9ff0ff 12%,var(--cy) 35%,var(--vi) 75%,#2a1d6e 100%);box-shadow:0 0 30px rgba(67,224,255,.45),inset -6px -8px 16px rgba(0,0,0,.35);flex:none;animation:hob 6s ease-in-out infinite}
@keyframes hob{0%,100%{transform:translateY(0) scale(1)}50%{transform:translateY(-3px) scale(1.03)}}
.h-hi{font:700 24px/1.15 Inter,system-ui;letter-spacing:-.02em}.h-sub{font:500 13px/1.3 Inter,system-ui;color:var(--mu);margin-top:3px}
.h-search{display:flex;align-items:center;gap:10px;padding:13px 14px;border-radius:18px;background:var(--card);border:1px solid var(--line);color:var(--mu);font:500 14px Inter,system-ui;margin-bottom:14px}
.h-search kbd{margin-left:auto;font:600 10px Inter;border:1px solid var(--line);border-radius:6px;padding:2px 6px}
.h-brief{padding:16px!important;margin-bottom:12px}
.h-brief .t{font:600 16px/1.45 Inter,system-ui;letter-spacing:-.01em;margin:6px 0 10px}
.h-act{display:flex;align-items:center;gap:12px;padding:11px 0;border-top:1px solid var(--line)}
.h-act .ic{width:34px;height:34px;border-radius:12px;display:grid;place-items:center;background:rgba(255,255,255,.06);flex:none;font-size:16px}
.h-act b{font:600 14px/1.25 Inter,system-ui;display:block}.h-act small{font:500 12px/1.3 Inter,system-ui;color:var(--mu)}
.h-act .go{margin-left:auto;color:var(--mu);font-size:18px}
.bento{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px}
.bx{padding:14px!important;min-height:96px;display:flex;flex-direction:column;justify-content:space-between;cursor:pointer}
.bx .n{font:700 30px/1 Inter,system-ui;letter-spacing:-.03em}.bx .k{font:600 12px Inter,system-ui;color:var(--mu)}.bx .d{font:500 11.5px Inter,system-ui;color:var(--mu)}
.bx.w2{grid-column:span 2}
.bx .spark{height:28px;width:100%}
.h-due{display:flex;gap:10px;overflow-x:auto;padding:2px 2px 6px;scrollbar-width:none;margin-bottom:6px}.h-due::-webkit-scrollbar{display:none}
.dc{min-width:156px;max-width:156px;padding:12px!important;cursor:pointer}
.dc .dd{font:700 22px/1 Inter,system-ui}.dc .dl{font:600 11px Inter;color:var(--mu);letter-spacing:.06em;text-transform:uppercase}.dc .dn{font:600 13px/1.3 Inter,system-ui;margin-top:8px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.dc .dk{font:500 11.5px Inter;color:var(--mu);margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.stack{display:flex;height:12px;border-radius:999px;overflow:hidden;background:rgba(255,255,255,.06);margin:10px 0 12px}
.stack i{display:block;height:100%}
.leg{display:grid;grid-template-columns:1fr 1fr;gap:6px 14px}.leg span{display:flex;align-items:center;gap:8px;font:500 12.5px Inter,system-ui;color:var(--mu)}.leg span b{margin-left:auto;color:var(--tx)}.leg i{width:8px;height:8px;border-radius:3px;flex:none}
.qa2{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:12px}
.qa2 button{background:var(--card);border:1px solid var(--line);border-radius:18px;color:var(--tx);padding:12px 4px;display:flex;flex-direction:column;align-items:center;gap:7px;font:600 11.5px/1.2 Inter,system-ui}
.qa2 button span{font-size:20px}
.tk{display:flex;align-items:center;gap:12px;padding:11px 0;border-top:1px solid var(--line)}.tk:first-of-type{border-top:none}
.tk .cb{width:22px;height:22px;border-radius:8px;border:1.5px solid rgba(255,255,255,.25);flex:none}
.tk b{font:550 14px/1.3 Inter,system-ui}.tk small{display:block;font:500 12px Inter;color:var(--mu)}
.pill-row{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;margin:0 0 12px}.pill-row::-webkit-scrollbar{display:none}
.pill{display:flex;align-items:center;gap:8px;padding:9px 12px;border-radius:999px;background:var(--card);border:1px solid var(--line);font:600 12.5px Inter,system-ui;white-space:nowrap;cursor:pointer}
.pill.warn{border-color:rgba(255,200,87,.35);color:var(--am)}.pill.bad{border-color:rgba(255,92,122,.35);color:var(--bad)}.pill.ok{border-color:rgba(61,220,151,.35);color:var(--ok)}
.feed div{display:flex;gap:10px;padding:9px 0;border-top:1px solid var(--line);font:500 13px/1.35 Inter,system-ui}.feed div:first-child{border-top:none}.feed time{color:var(--mu);font-size:11.5px;white-space:nowrap;margin-left:auto}
.hcard{padding:14px 16px!important;margin-bottom:12px}
.hhead{display:flex;align-items:center;justify-content:space-between;margin-bottom:4px}.hhead b{font:700 15px Inter,system-ui;letter-spacing:-.01em}.hhead a{font:600 12.5px Inter;color:var(--cy);cursor:pointer}
@media(prefers-reduced-motion:reduce){.h-orb{animation:none}}
@media(min-width:900px){.bento{grid-template-columns:repeat(4,1fr)}.bx.w2{grid-column:span 2}}
`;const st=document.createElement('style');st.id='v15css';st.textContent=css;document.head.appendChild(st);
/* nav: icons + labels */
const NI={home:'⌂',pipeline:'▦',inbox:'⇩',modules:'☷'};const LB={home:'Home',pipeline:'Pipeline',inbox:'Inbox',modules:'Modules'};
document.querySelectorAll('#nav button[data-v]').forEach(b=>{const v=b.dataset.v;const bd=b.querySelector('.badge');b.innerHTML=`<span class="ni">${NI[v]||'•'}</span>${LB[v]||v}`;if(bd)b.appendChild(bd)});
/* data helpers */
const live=()=>S.tenders.filter(t=>!t.archived&&LIVE.includes(t.stage));
const dl=t=>{const a=[t.qd,t.pbm,t.due].map(d=>({d,n:days(d)})).filter(x=>x.d&&x.n!==null&&x.n>=0).sort((a,b)=>a.n-b.n)[0];return a?{...a,k:a.d===t.qd?'Queries':a.d===t.pbm?'Pre-bid':'Closing'}:null};
const greet=()=>{const h=new Date().getHours();return h<12?'Good morning':h<17?'Good afternoon':'Good evening'};
const name=()=>((S.settings.mySig||'').split('\n')[0]||'Parthav').split(' ')[0];
const spark=vals=>{const m=Math.max(1,...vals);const w=120,h=28;const pts=vals.map((v,i)=>`${(i/(vals.length-1||1))*w},${h-2-(v/m)*(h-6)}`).join(' ');return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="url(#sg)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><defs><linearGradient id="sg" x1="0" x2="1"><stop offset="0" stop-color="#43E0FF"/><stop offset="1" stop-color="#8E7CFF"/></linearGradient></defs></svg>`};
const COL={Screening:'#8C9DB6',Decided:'#43E0FF','With heads':'#8E7CFF','Pre-bid':'#FFC857','Bid prep':'#FF9A4D',Submitted:'#3DDC97'};
V.home=()=>{const L=live();const today=iso(Date.now());const A=(window.alerts?alerts():[]).slice(0,30);
 const due7=L.filter(t=>{const x=dl(t);return x&&x.n<=7});const heads=L.filter(t=>t.stage==='With heads');const need=L.filter(t=>t.brain&&t.brain.need&&t.brain.need.length);
 const rl=L.filter(t=>t.stage!=='Submitted'||days(t.due)>=-2);const chk=rl.filter(t=>t.checked===today).length;
 const won=S.tenders.filter(t=>t.stage==='Won').length,lost=S.tenders.filter(t=>t.stage==='Lost').length;const wr=won+lost?Math.round(won/(won+lost)*100):null;
 const wk=[...Array(8)].map((_,i)=>{const a=Date.now()-(7-i)*7*864e5,b=a+7*864e5;return S.tenders.filter(t=>(t.created||t.upd||0)>=a&&(t.created||t.upd||0)<b).length});
 const setupMiss=[!(window.Brain&&Brain.get()),!S.settings.headsTo,!S.settings.nascentLoaded,!(S.tenders.length>=100||S.settings.seeded)].filter(Boolean).length;
 /* AI brief: what matters most right now */
 const acts=[];const top=[...L].map(t=>({t,x:dl(t)})).filter(o=>o.x).sort((a,b)=>a.x.n-b.x.n);
 top.slice(0,2).forEach(({t,x})=>acts.push({ic:x.n<=2?'⏰':'📅',b:`${x.k} ${x.n===0?'today':'in '+x.n+' day'+(x.n>1?'s':'')}: ${t.short||t.name||t.id}`,s:`${t.id} · ${t.stage}`,go:`App.go('tender','${esc(t.id)}')`}));
 if(heads.length)acts.push({ic:'🗣',b:`${heads.length} tender${heads.length>1?'s':''} waiting for heads`,s:'Record what they said in one tap',go:"App.go('tenders')"});
 if(rl.length-chk>0)acts.push({ic:'🌐',b:`Portal round: ${rl.length-chk} left today`,s:`${chk}/${rl.length} checked`,go:"App.go('round')"});
 if(need.length)acts.push({ic:'🧠',b:`${need.length} BNB${need.length>1?'s':''} need Claude`,s:'Points the offline brain could not decide',go:"App.go('tenders')"});
 const brief=L.length?`${L.length} live tenders · ${due7.length} with a date this week${heads.length?' · '+heads.length+' with heads':''}.`:'No live tenders yet. Share an RFP or import your T247 Excel to start.';
 const stages=['Screening','Decided','With heads','Pre-bid','Bid prep','Submitted'];const cnt=stages.map(s=>L.filter(t=>t.stage===s).length);const tot=cnt.reduce((a,b)=>a+b,0)||1;
 const tasks=S.tasks.filter(x=>x.st!=='Done').sort((a,b)=>(a.due||'9')<(b.due||'9')?-1:1).slice(0,4);
 const feed=S.tenders.flatMap(t=>(t.log||[]).slice(-2).map(l=>({t,l}))).sort((a,b)=>(b.l.at||0)-(a.l.at||0)).slice(0,5);
 return `
 <div class="h-hero"><div class="h-orb" onclick="Nova.listen&&Nova.listen()" title="Talk to Nova"></div><div><div class="h-hi">${greet()}, ${esc(name())}</div><div class="h-sub">${new Date().toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'short'})} · ${L.length} live · ${S.settings.lastSweep?'autopilot on':'ready'}</div></div></div>
 <div class="h-search" onclick="App.searchOpen()">⌕ <span>Search tenders, T247 ID, client, RFP text…</span><kbd>/</kbd></div>
 <div class="pill-row">${setupMiss?`<span class="pill bad" onclick="App.go('setup')">🧩 Setup · ${setupMiss} left</span>`:''}<span class="pill ${chk<rl.length?'warn':'ok'}" onclick="App.go('round')">🌐 Round ${chk}/${rl.length}</span>${need.length?`<span class="pill warn" onclick="App.go('tenders')">🧠 Needs Claude · ${need.length}</span>`:''}<span class="pill" onclick="App.go('autopilot')">⚡ Autopilot ${S.settings.apMaster===false?'off':'on'}</span><span class="pill" onclick="App.go('alerts')">🔔 ${A.length} alert${A.length!==1?'s':''}</span></div>
 <div class="hud h-brief"><span class="lbl">✦ Today</span><div class="t">${esc(brief)}</div>${acts.slice(0,4).map(a=>`<div class="h-act" onclick="${a.go}"><span class="ic">${a.ic}</span><span style="min-width:0"><b>${esc(a.b)}</b><small>${esc(a.s)}</small></span><span class="go">›</span></div>`).join('')||'<div class="h-act"><span class="ic">✓</span><span><b>All clear</b><small>Nothing urgent right now</small></span></div>'}</div>
 <div class="bento">
  <div class="hud bx" onclick="App.go('tenders')"><span class="k">Live tenders</span><span class="n">${L.length}</span><span class="d">${cnt[0]} screening · ${cnt[3]+cnt[4]} in prep</span></div>
  <div class="hud bx" onclick="App.go('calendar')"><span class="k">Due ≤ 7 days</span><span class="n" style="color:${due7.length?'var(--am)':'var(--tx)'}">${due7.length}</span><span class="d">${due7[0]?'next: '+esc((due7[0].short||due7[0].name||due7[0].id).slice(0,22)):'nothing due'}</span></div>
  <div class="hud bx" onclick="App.go('tenders')"><span class="k">With heads</span><span class="n" style="color:var(--vi)">${heads.length}</span><span class="d">awaiting decision</span></div>
  <div class="hud bx" onclick="App.go('reports')"><span class="k">Win rate</span><span class="n" style="color:var(--ok)">${wr===null?'—':wr+'%'}</span><span class="d">${won} won · ${lost} lost</span></div>
  <div class="hud bx w2" onclick="App.go('reports')"><div class="hhead"><span class="k">New tenders · last 8 weeks</span><b>${wk.reduce((a,b)=>a+b,0)}</b></div>${spark(wk)}</div>
 </div>
 ${top.length?`<div class="hhead" style="margin:6px 4px 8px"><b>Next deadlines</b><a onclick="App.go('calendar')">Calendar</a></div><div class="h-due">${top.slice(0,10).map(({t,x})=>`<div class="hud dc" onclick="App.go('tender','${esc(t.id)}')"><span class="dl" style="color:${x.n<=2?'var(--bad)':x.n<=7?'var(--am)':'var(--mu)'}">${x.k}</span><div class="dd">${x.n===0?'Today':x.n+'d'}</div><div class="dn">${esc(t.short||t.name||t.id)}</div><div class="dk">${esc(t.client||t.id)}</div></div>`).join('')}</div>`:''}
 <div class="qa2"><button onclick="App.go('inbox')"><span>⇪</span>Share RFP</button><button onclick="App.go('round')"><span>🌐</span>Daily round</button><button onclick="App.go('fromheads')"><span>📨</span>From heads</button><button onclick="App.go('newtender')"><span>＋</span>New tender</button></div>
 <div class="hud hcard"><div class="hhead"><b>Pipeline</b><a onclick="App.go('pipeline')">Board</a></div><div class="stack">${stages.map((s,i)=>cnt[i]?`<i style="width:${cnt[i]/tot*100}%;background:${COL[s]}"></i>`:'').join('')}</div><div class="leg">${stages.map((s,i)=>`<span><i style="background:${COL[s]}"></i>${s}<b>${cnt[i]}</b></span>`).join('')}</div></div>
 <div class="hud hcard"><div class="hhead"><b>My tasks</b><a onclick="App.go('tasks')">All</a></div>${tasks.map(x=>`<div class="tk"><span class="cb"></span><span style="min-width:0"><b>${esc(x.title)}</b><small>${x.due?fmtD(x.due):'no date'}${x.auto?' · auto':''}</small></span></div>`).join('')||'<div class="mu" style="padding:8px 0">No open tasks 🎉</div>'}</div>
 ${feed.length?`<div class="hud hcard"><div class="hhead"><b>Recent activity</b></div><div class="feed">${feed.map(f=>`<div onclick="App.go('tender','${esc(f.t.id)}')"><span style="min-width:0">${esc((f.l.what||'').slice(0,80))}<br><small class="mu">${esc(f.t.short||f.t.id)}</small></span><time>${f.l.at?ago(f.l.at):''}</time></div>`).join('')}</div></div>`:''}`};
/* keyboard "/" opens search on laptop */
document.addEventListener('keydown',e=>{if(e.key==='/'&&!/input|textarea/i.test(document.activeElement.tagName)){e.preventDefault();App.searchOpen()}});
if(window.BD_VER)window.BD_VER=BD_VER.replace(/v\d+$/,'v31');
setTimeout(()=>{if(App.cur==='home')App.refresh()},50);
})();
(function(){const _go=App.go.bind(App);App.go=function(...a){const r=_go(...a);try{const t=document.getElementById('title'),c=document.getElementById('crumb');if(App.cur==='home'){t.textContent='Bid Desk';c.textContent='NASCENT'}}catch(e){}return r};
const s=document.createElement('style');s.textContent='.sheet .sbody,#sbody{background:rgba(14,20,32,.96)!important;border:1px solid var(--line)!important;border-radius:28px 28px 0 0!important;backdrop-filter:blur(24px)}#view>.row{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}#view>.row::-webkit-scrollbar{display:none}';document.head.appendChild(s);if(App.cur==='home')App.go('home')})();
/* Nova / Jarvis voice: optional (Settings) — off = no mic button, no orb, plain avatar */
(function(){const apply=()=>{const off=S.settings.nova===false;document.body.classList.toggle('nonova',off);const m=document.querySelector('#nav .mic');if(m){if(off){m.innerHTML='＋';m.setAttribute('aria-label','New tender');m.onclick=()=>App.go('newtender')}else{m.innerHTML='🎙';m.setAttribute('aria-label','Talk to Nova');m.onclick=()=>Nova.listen()}}};
const s=document.createElement('style');s.textContent='.nonova .h-orb{background:linear-gradient(135deg,var(--cy),var(--vi))!important;animation:none!important;box-shadow:none!important;display:grid;place-items:center;font:700 20px Inter,system-ui;color:#04121c}.nonova .h-orb:after{content:"P"}';document.head.appendChild(s);
window.setNova=v=>{S.settings.nova=v;save('settings');apply();App.refresh();toast(v?'Nova voice assistant is ON':'Nova voice assistant is OFF (you can turn it on any time in Settings)')};
const _set=V.settings;V.settings=()=>`<div class="hud col"><div class="row"><span><b>🎙 Nova voice assistant</b><div class="mu">Talk to the app ("show tenders due this week", "open BDA tender"). Off = the middle button becomes ＋ New tender.</div></span>${sw(S.settings.nova!==false,'v=>setNova(v)')}</div></div>`+_set();
const _h=V.home;V.home=()=>{const h=_h();return S.settings.nova===false?h.replace('onclick="Nova.listen&&Nova.listen()" title="Talk to Nova"','onclick="App.go(\'settings\')" title="Settings"'):h};
setTimeout(apply,300)})();
