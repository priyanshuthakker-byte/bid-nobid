/* Bid Desk v23 — "Calm premium" design: one font, one accent, clean cards, fixed bottom dock, new Home, light mode everywhere */
(function(){
const css=document.createElement('style');css.id='calm';css.textContent=`
:root{--ff:Inter,"SF Pro Text",-apple-system,"Segoe UI",Roboto,system-ui,sans-serif;
--bg:#0E1014;--card:#16191F;--card2:#1D2129;--line:rgba(255,255,255,.075);--tx:#EDEFF3;--mu:#8D96A8;--ac:#7B93FF;--acs:rgba(123,147,255,.14);
--ok:#3CCB8B;--am:#E8B04B;--bad:#F0616D;--okb:rgba(60,203,139,.13);--amb:rgba(232,176,75,.14);--badb:rgba(240,97,109,.13);--sh:0 1px 0 rgba(255,255,255,.03) inset;
--cy:var(--ac);--vi:var(--ac);--or:var(--am);--rd:var(--bad);--pn:var(--card);--ln:var(--line);--r:18px}
html.light{--bg:#F5F6F8;--card:#FFFFFF;--card2:#F0F2F5;--line:rgba(17,24,39,.08);--tx:#111827;--mu:#6B7280;--ac:#3D5AFE;--acs:rgba(61,90,254,.09);
--ok:#15925A;--am:#B7770B;--bad:#D92D3A;--okb:rgba(21,146,90,.10);--amb:rgba(183,119,11,.11);--badb:rgba(217,45,58,.09);--sh:0 1px 2px rgba(17,24,39,.05),0 4px 14px rgba(17,24,39,.04)}
html,body{background:var(--bg)!important;color:var(--tx)!important}
body{background-image:none!important;font:400 15px/1.45 var(--ff)!important;padding:0 0 108px!important;-webkit-font-smoothing:antialiased;letter-spacing:-.006em}
body *:not(pre):not(code){font-family:var(--ff)!important;text-shadow:none!important}
#scan,.h-orb:after{display:none!important}
/* header */
#top{position:sticky;top:0;z-index:30;background:color-mix(in srgb,var(--bg) 88%,transparent)!important;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border:none!important;padding:calc(env(safe-area-inset-top) + 10px) 14px 10px!important;gap:8px;box-shadow:none!important}
#top>div:first-child{min-width:0;flex:1}
#crumb{display:none!important}
#title{font:700 clamp(18px,5.4vw,22px)/1.2 var(--ff)!important;letter-spacing:-.02em!important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--tx)!important;margin:0!important}
.ib,#top button{width:38px!important;height:38px!important;min-width:38px;border-radius:12px!important;background:var(--card2)!important;border:1px solid var(--line)!important;color:var(--tx)!important;font-size:16px!important;display:grid!important;place-items:center;padding:0!important;box-shadow:none!important}
#top .row{gap:6px!important;flex-wrap:nowrap}
.badge{background:var(--bad)!important;color:#fff!important;font:700 10px/16px var(--ff)!important;min-width:16px;height:16px;border-radius:8px!important;box-shadow:0 0 0 2px var(--bg)!important}
#view{padding:4px 14px 0!important;max-width:760px;margin:0 auto}
/* cards */
.hud,.card,.bx,.h-brief,details.acc,.aicard{background:var(--card)!important;border:1px solid var(--line)!important;border-radius:var(--r)!important;box-shadow:var(--sh)!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important;color:var(--tx)}
.hud{padding:16px!important;margin:12px 0!important}
.hud .hud{background:var(--card2)!important;box-shadow:none!important}
.card{padding:14px 16px!important}
.card b,.hud b{font-weight:600}
.lbl,.sec{font:600 12px/1.3 var(--ff)!important;letter-spacing:.02em!important;color:var(--mu)!important;text-transform:none!important}
.mu,small{color:var(--mu)!important}
.num{font:700 26px/1.1 var(--ff)!important;color:var(--tx)!important}
hr{border:none;border-top:1px solid var(--line)}
/* buttons */
.btn{background:var(--ac)!important;color:#fff!important;border:none!important;border-radius:14px!important;min-height:48px;font:600 15px/1.2 var(--ff)!important;letter-spacing:0!important;text-transform:none!important;box-shadow:none!important;padding:12px 16px!important}
.btn2{background:var(--card2)!important;color:var(--tx)!important;border:1px solid var(--line)!important}
.btnr{background:var(--bad)!important}
.btn:active,.chip:active{transform:scale(.98)}
.chip,.pill{background:var(--card2)!important;color:var(--tx)!important;border:1px solid var(--line)!important;border-radius:999px!important;font:500 13px/1.2 var(--ff)!important;padding:8px 13px!important;text-transform:none!important;letter-spacing:0!important;box-shadow:none!important}
.chip.on,.chip[aria-pressed=true]{background:var(--acs)!important;color:var(--ac)!important;border-color:transparent!important}
input,select,textarea{background:var(--card2)!important;color:var(--tx)!important;border:1px solid var(--line)!important;border-radius:12px!important;font:400 15px/1.3 var(--ff)!important;padding:11px 12px!important;box-shadow:none!important;outline:none}
input:focus,select:focus,textarea:focus{border-color:var(--ac)!important;box-shadow:0 0 0 3px var(--acs)!important}
/* tags */
.tag,.ft span{font:600 11.5px/1 var(--ff)!important;padding:5px 8px!important;border-radius:8px!important;border:none!important;background:var(--card2)!important;color:var(--mu)!important;letter-spacing:0!important;text-transform:none!important}
.ft{gap:5px!important;margin-top:8px!important}
.tag.ok,.ft .ok,.tag.Met,.tag.Done,.tag.BID{background:var(--okb)!important;color:var(--ok)!important}
.tag.warn,.ft .warn,.tag.Fix,.tag.Pending,.tag.CONDITIONAL{background:var(--amb)!important;color:var(--am)!important}
.tag.bad,.ft .bad,.tag.Lost,.tag.NO-BID{background:var(--badb)!important;color:var(--bad)!important}
.tag.info,.ft .info{background:var(--acs)!important;color:var(--ac)!important}
/* bottom dock */
#nav{position:fixed!important;left:12px!important;right:12px!important;bottom:calc(env(safe-area-inset-bottom) + 10px)!important;top:auto!important;height:64px!important;max-width:520px;margin:0 auto;z-index:40;display:flex!important;align-items:center;justify-content:space-around;
 background:color-mix(in srgb,var(--card) 92%,transparent)!important;backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border:1px solid var(--line)!important;border-radius:22px!important;box-shadow:0 10px 30px rgba(0,0,0,.22)!important;padding:0 6px!important;transform:none!important}
#nav button{flex:1;height:52px;display:flex!important;flex-direction:column;align-items:center;justify-content:center;gap:4px;background:none!important;border:none!important;color:var(--mu)!important;font:600 10.5px/1 var(--ff)!important;letter-spacing:0!important;text-transform:none!important;border-radius:14px!important;position:relative;box-shadow:none!important}
#nav button .ni{display:grid;place-items:center;filter:none!important;font-size:0!important}#nav button .ni svg{width:22px;height:22px}
#nav button.on{color:var(--ac)!important}#nav button.on .ni{background:var(--acs);border-radius:10px;padding:2px 12px}
#nav button.mic{flex:none!important;width:54px!important;height:54px!important;border-radius:18px!important;background:var(--ac)!important;color:#fff!important;font-size:24px!important;margin:0 4px;box-shadow:0 6px 16px color-mix(in srgb,var(--ac) 40%,transparent)!important;transform:translateY(-10px)}
#nav button.mic .ni{background:none!important;padding:0}#nav .badge{position:absolute;top:4px;right:calc(50% - 20px)}
/* toast at the top, small, never over buttons */
#toast{top:calc(env(safe-area-inset-top) + 64px)!important;bottom:auto!important;left:14px!important;right:14px!important;max-width:520px;margin:0 auto;z-index:60;padding:11px 14px!important;border-radius:14px!important;font:500 13.5px/1.35 var(--ff)!important;background:var(--tx)!important;color:var(--bg)!important;border:none!important;box-shadow:0 8px 24px rgba(0,0,0,.25)!important}
#toast .lbl{display:none!important}#toast *{color:var(--bg)!important}#toast button{color:var(--ac)!important}
.undo{background:var(--tx)!important;color:var(--bg)!important;bottom:calc(env(safe-area-inset-bottom) + 86px)!important}
/* sheet */
.sheet,#sheet{background:var(--card)!important;color:var(--tx)!important;border:1px solid var(--line)!important;border-radius:24px 24px 0 0!important;box-shadow:0 -10px 40px rgba(0,0,0,.25)!important}
#sbody{padding-bottom:calc(env(safe-area-inset-bottom) + 20px)}
/* side panel */
#sbar{background:var(--card)!important;border-right:1px solid var(--line)!important;color:var(--tx)!important;padding:calc(env(safe-area-inset-top) + 14px) 12px 100px!important;box-shadow:12px 0 40px rgba(0,0,0,.25)!important}
#sbar .grid2{display:block!important}
#sbar .mod{display:flex!important;flex-direction:row!important;align-items:center;gap:12px;padding:11px 12px!important;margin:2px 0!important;border-radius:12px!important;background:none!important;border:none!important;box-shadow:none!important;min-height:0!important}
#sbar .mod span:first-child{font-size:18px!important;width:26px;text-align:center}#sbar .mod b{font:500 14.5px var(--ff)!important;flex:1}#sbar .mod .mu,#sbar .mod small{display:none}
#sbar .mod.cur{background:var(--acs)!important;color:var(--ac)!important}#sbar .mod .cnt{font:600 12px var(--ff)!important;color:var(--mu)!important;background:var(--card2);border-radius:8px;padding:2px 7px}
#sbar .sec{margin:14px 10px 4px!important}#sbar input{margin:8px 0!important}
.sbk,#sbk{background:rgba(0,0,0,.35)!important}
#top #hamb{display:none!important}
body.at-home #top button[aria-label=Back]{display:none!important}
body:not(.at-home) #top button[aria-label=Refresh]{display:none!important}
/* misc */
details.acc>summary{font:600 15px var(--ff)!important;padding:15px 16px!important}
.bcol{background:var(--card2)!important;border:1px solid var(--line)!important;border-radius:18px!important}
.board .card{background:var(--card)!important}
.stack{background:var(--card2)!important;border-radius:6px!important;height:8px!important;overflow:hidden}
.mod.hud{min-height:0}
#gsearch{background:var(--bg)!important;border-bottom:1px solid var(--line)!important;padding:8px 14px!important}
#busy,.busy{background:color-mix(in srgb,var(--bg) 80%,transparent)!important}
.pri .ac{background:var(--acs)!important;color:var(--ac)!important;border:none!important}
.pri .rk{background:var(--acs)!important;color:var(--ac)!important}
/* ===== NEW HOME ===== */
.c-hero{display:flex;gap:16px;align-items:center;padding:6px 2px 4px}
.c-ring{position:relative;width:92px;height:92px;flex:none}.c-ring svg{width:92px;height:92px;transform:rotate(-90deg)}
.c-ring .v{position:absolute;inset:0;display:grid;place-items:center;text-align:center;line-height:1.1}.c-ring .v b{font:700 22px var(--ff)}.c-ring .v small{display:block;font:500 10.5px var(--ff)}
.c-hi{font:700 21px/1.2 var(--ff);letter-spacing:-.02em}.c-sub{font:500 13px var(--ff);color:var(--mu);margin:2px 0 8px}
.c-st{font:500 13.5px/1.6 var(--ff);color:var(--mu)}.c-st b{color:var(--tx);font-weight:700;display:inline-block;min-width:18px}
.c-search{display:flex;align-items:center;gap:10px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin:14px 0 4px;color:var(--mu);font:400 14.5px var(--ff);box-shadow:var(--sh)}
.c-sec{display:flex;justify-content:space-between;align-items:baseline;margin:22px 2px 8px}.c-sec h3{margin:0;font:700 17px var(--ff);letter-spacing:-.01em}.c-sec a{font:600 13px var(--ff);color:var(--ac)}
.c-list{background:var(--card);border:1px solid var(--line);border-radius:18px;box-shadow:var(--sh);overflow:hidden}
.c-row{padding:14px 16px;border-top:1px solid var(--line)}.c-row:first-child{border-top:none}
.c-row .t{display:flex;align-items:center;gap:10px}.c-row .dot{width:9px;height:9px;border-radius:50%;flex:none}
.c-row .nm{flex:1;min-width:0;font:600 15px/1.3 var(--ff);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.c-row .dd{font:600 12.5px var(--ff);color:var(--mu);flex:none}
.c-row .meta{font:400 12.5px var(--ff);color:var(--mu);margin:3px 0 10px 19px}
.c-row .go{margin-left:19px;display:inline-flex;align-items:center;gap:6px;background:var(--acs);color:var(--ac);border:none;border-radius:10px;padding:8px 12px;font:600 13px var(--ff)}
.c-week{display:grid;grid-template-columns:repeat(7,1fr);gap:6px}
.c-day{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:8px 0 9px;text-align:center;box-shadow:var(--sh)}.c-day small{display:block;font:600 10.5px var(--ff);text-transform:uppercase}.c-day b{display:block;font:700 17px/1.3 var(--ff)}
.c-day i{display:block;height:6px;margin-top:3px}.c-day i span{display:inline-block;width:5px;height:5px;border-radius:50%;margin:0 1px}
.c-day.tod{background:var(--ac);border-color:var(--ac)}.c-day.tod *{color:#fff!important}.c-day.sel{outline:2px solid var(--ac);outline-offset:1px}
.c-qa{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.c-qa div{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px;box-shadow:var(--sh);display:flex;flex-direction:column;gap:8px;min-height:96px;position:relative}
.c-qa .ic{width:36px;height:36px;border-radius:11px;display:grid;place-items:center;font-size:18px;background:var(--acs)}.c-qa b{font:600 14.5px var(--ff)}.c-qa small{font:400 12px/1.3 var(--ff)}
.c-qa .n{position:absolute;top:12px;right:12px;font:700 12px var(--ff);background:var(--bad);color:#fff;border-radius:9px;padding:2px 7px}
.c-pipe{display:flex;height:10px;border-radius:6px;overflow:hidden;background:var(--card2);gap:2px}.c-pipe i{display:block}
.c-leg{display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:12px}.c-leg span{font:500 12.5px var(--ff);color:var(--mu);display:flex;align-items:center;gap:6px}.c-leg i{width:8px;height:8px;border-radius:3px;display:inline-block}.c-leg b{color:var(--tx)}
.c-kpi{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.c-kpi div{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:12px;box-shadow:var(--sh)}.c-kpi b{display:block;font:700 22px/1.2 var(--ff)}.c-kpi small{font:500 11.5px var(--ff)}
.c-banner{display:flex;gap:12px;align-items:center;background:var(--amb);border-radius:16px;padding:12px 14px;margin:12px 0;font:500 13.5px/1.35 var(--ff);color:var(--tx)}.c-banner b{color:var(--am)}
`;document.head.appendChild(css);
/* one font: Inter */
if(!document.getElementById('interfont')){const l=document.createElement('link');l.id='interfont';l.rel='stylesheet';l.href='https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap';document.head.appendChild(l)}
/* clean line icons for the dock */
const I={home:'<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',tenders:'<rect x="4" y="3" width="16" height="18" rx="2.5"/><path d="M8 8h8M8 12h8M8 16h5"/>',pipeline:'<rect x="3" y="4" width="5" height="16" rx="1.5"/><rect x="10" y="4" width="5" height="11" rx="1.5"/><rect x="17" y="4" width="4" height="7" rx="1.5"/>',inbox:'<path d="M3 13h5l1.5 3h5L16 13h5"/><path d="M5.5 5h13L21 13v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6z"/>',modules:'<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>'};
const svg=k=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${I[k]||I.modules}</svg>`;
const LBL={home:'Home',tenders:'Tenders',pipeline:'Pipeline',inbox:'Inbox',modules:'More'};
function dock(){const n=document.getElementById('nav');if(!n)return;const b=n.querySelectorAll('button[data-v]');if(b[1]&&b[1].dataset.v==='pipeline')b[1].dataset.v='tenders';
 n.querySelectorAll('button[data-v]').forEach(x=>{const v=x.dataset.v;const bd=x.querySelector('.badge');x.innerHTML=`<span class="ni">${svg(v)}</span>${LBL[v]||v}`;if(bd)x.appendChild(bd);x.onclick=()=>v==='modules'&&window.Side?Side.open():App.go(v)});
 const m=n.querySelector('.mic');if(m&&S.settings.nova===false){m.innerHTML='＋';m.setAttribute('aria-label','New tender');m.onclick=()=>App.go('newtender')}}
window.addEventListener('load',()=>setTimeout(dock,50));setTimeout(dock,300);
/* ===== NEW HOME ===== */
const STG=[['Screening','#8D96A8'],['Decided','#7B93FF'],['With heads','#B48CFF'],['Pre-bid','#E8B04B'],['Bid prep','#3CCB8B'],['Submitted','#2EA3C9']];
const ring=(p,c)=>{const r=40,C=2*Math.PI*r;return`<svg viewBox="0 0 92 92"><circle cx="46" cy="46" r="${r}" fill="none" stroke="var(--card2)" stroke-width="9"/><circle cx="46" cy="46" r="${r}" fill="none" stroke="${c}" stroke-width="9" stroke-linecap="round" stroke-dasharray="${C}" stroke-dashoffset="${C*(1-p/100)}" style="transition:stroke-dashoffset .8s cubic-bezier(.2,.8,.2,1)"/></svg>`};
const hi=()=>{const h=new Date().getHours();return h<12?'Good morning':h<17?'Good afternoon':'Good evening'};
const nm=t=>t.short||t.name||t.id;
let selDay=null;window.HomeDay=d=>{selDay=selDay===d?null:d;App.refresh()};
V.home=()=>{const L=S.tenders.filter(t=>!t.archived&&LIVE.includes(t.stage));const td=iso(Date.now());
 const rl=L.filter(t=>t.stage!=='Submitted'||days(t.due)>=-2);const chk=rl.filter(t=>t.checked===td).length;const pct=rl.length?Math.round(chk/rl.length*100):100;
 const top=(window.top3?top3():[]);const qd7=L.filter(t=>{const q=days(t.qd);return q!==null&&q>=0&&q<=7}).length;const heads=L.filter(t=>t.stage==='With heads').length;
 const A=(window.alerts?alerts():[]).filter(a=>a.lvl==='red');const setup=[!(window.Brain&&Brain.get()),!S.settings.headsTo,!S.settings.nascentLoaded].filter(Boolean).length;
 /* week strip */
 const wk=[...Array(7)].map((_,i)=>{const d=new Date(Date.now()+i*864e5);const k=iso(d);const ev=[];L.forEach(t=>{[['qd','Queries','var(--am)'],['pbm','Pre-bid meeting','var(--ac)'],['due','Closes','var(--bad)']].forEach(([f,l,c])=>{if(t[f]===k)ev.push({t,l,c})})});return{d,k,ev}});
 const dayEv=selDay?(wk.find(w=>w.k===selDay)||{ev:[]}).ev:wk.flatMap(w=>w.ev.map(e=>({...e,k:w.k}))).slice(0,6);
 const cnt=STG.map(([s,c])=>[s,c,L.filter(t=>t.stage===s).length]);const tot=cnt.reduce((a,x)=>a+x[2],0)||1;
 const won=S.tenders.filter(t=>t.stage==='Won').length,lost=S.tenders.filter(t=>t.stage==='Lost').length;
 const sentToday=S.settings.lastStatus===td;
 return `
 <div class="c-hero"><div class="c-ring">${ring(pct,pct>=100?'var(--ok)':'var(--ac)')}<div class="v"><div><b>${pct}%</b><small class="mu">round</small></div></div></div>
 <div style="min-width:0"><div class="c-hi">${hi()}, ${esc(S.settings.name||'Parthav')}</div><div class="c-sub">${new Date().toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long'})}</div>
 <div class="c-st"><b>${Math.min(top.length,5)}</b> to do today</div><div class="c-st"><b>${qd7}</b> query deadline${qd7!==1?'s':''} this week</div><div class="c-st"><b>${heads}</b> with heads</div></div></div>
 <div class="c-search" onclick="App.searchOpen()"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>Search tender no., T247 ID, client…</div>
 ${setup?`<div class="c-banner" onclick="App.go('setup')"><span style="font-size:20px">🧩</span><span><b>Setup: ${setup} step${setup>1?'s':''} left</b><br>Finish it so the app can make BNBs and mails.</span></div>`:''}
 ${A.length?`<div class="c-banner" style="background:var(--badb)" onclick="App.go('alerts')"><span style="font-size:20px">⚠</span><span><b style="color:var(--bad)">${A.length} urgent</b><br>${esc(A[0].text)}${A.length>1?' · and '+(A.length-1)+' more':''}</span></div>`:''}
 <div class="c-sec"><h3>Today</h3>${top.length>5?`<a onclick="App.go('today')">See all ${top.length}</a>`:''}</div>
 <div class="c-list">${top.slice(0,5).map(({t,p})=>{const x=window.NEXT?NEXT(t):{t:'Open',go:`App.go('tender','${esc(t.id)}')`};const u=p.n?p.n[1]:99;return`<div class="c-row"><div class="t" onclick="App.go('tender','${esc(t.id)}')"><span class="dot" style="background:${u<=2?'var(--bad)':u<=5?'var(--am)':'var(--ok)'}"></span><span class="nm">${esc(nm(t))}</span><span class="dd">${p.n?(p.n[1]===0?'today':p.n[1]+'d'):''}</span></div><div class="meta">${p.n?esc(p.n[0])+' · ':''}${esc(t.stage)} · win ${p.win}%${t.value?' · ₹'+(+t.value).toFixed(1)+' Cr':''}</div><button class="go" onclick="${x.go}">${esc(x.t)} ›</button></div>`}).join('')||'<div class="c-row"><div class="t"><span class="dot" style="background:var(--ok)"></span><span class="nm">All clear for today</span></div><div class="meta">Nothing urgent. Import a T247 Excel or share an RFP to add work.</div></div>'}</div>
 <div class="c-sec"><h3>This week</h3><a onclick="App.go('calendar')">Calendar</a></div>
 <div class="c-week">${wk.map((w,i)=>`<div class="c-day ${i===0?'tod':''} ${selDay===w.k?'sel':''}" onclick="HomeDay('${w.k}')"><small class="mu">${w.d.toLocaleDateString('en-IN',{weekday:'short'})}</small><b>${w.d.getDate()}</b><i>${w.ev.slice(0,3).map(e=>`<span style="background:${i===0?'#fff':e.c}"></span>`).join('')}</i></div>`).join('')}</div>
 <div class="c-list" style="margin-top:10px">${dayEv.length?dayEv.map(e=>`<div class="c-row" style="padding:12px 16px" onclick="App.go('tender','${esc(e.t.id)}')"><div class="t"><span class="dot" style="background:${e.c}"></span><span class="nm" style="font-size:14px">${esc(nm(e.t))}</span><span class="dd">${esc(e.l)}${e.k&&!selDay?' · '+new Date(e.k+'T00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short'}):''}</span></div></div>`).join(''):`<div class="c-row mu" style="font-size:13.5px">No dates ${selDay?'on this day':'this week'}.</div>`}</div>
 <div class="c-sec"><h3>Quick actions</h3></div>
 <div class="c-qa">
  <div onclick="App.go('newtender')"><span class="ic">＋</span><b>New tender</b><small class="mu">Upload RFP / zip, read it</small></div>
  <div onclick="App.go('round')"><span class="ic">🌐</span><b>Daily round</b><small class="mu">${chk}/${rl.length} portals checked</small></div>
  <div onclick="${window.statusPreview?'statusPreview()':"App.go('reports')"}"><span class="ic">✉</span><b>Status mail</b><small class="mu">${sentToday?'Sent today':'Today’s update to heads'}</small></div>
  <div onclick="App.go('inbox')"><span class="ic">📥</span><b>Inbox</b><small class="mu">Shared files & mails</small>${S.inbox.length?`<span class="n">${S.inbox.length}</span>`:''}</div>
 </div>
 <div class="c-sec"><h3>Pipeline</h3><a onclick="App.go('pipeline')">Board</a></div>
 <div class="hud" style="margin-top:0!important"><div class="c-pipe">${cnt.filter(x=>x[2]).map(([s,c,n])=>`<i style="width:${n/tot*100}%;background:${c}"></i>`).join('')}</div><div class="c-leg">${cnt.map(([s,c,n])=>`<span onclick="App.go('tenders')"><i style="background:${c}"></i>${s} <b>${n}</b></span>`).join('')}</div></div>
 <div class="c-kpi"><div onclick="App.go('tenders')"><b>${L.length}</b><small class="mu">Live tenders</small></div><div onclick="App.go('reports')"><b style="color:var(--ok)">${won+lost?Math.round(won/(won+lost)*100)+'%':'—'}</b><small class="mu">Win rate</small></div><div onclick="App.go('money')"><b>${(S.emd||[]).filter(e=>e.status==='To arrange').length}</b><small class="mu">EMD to arrange</small></div></div>
 <div style="height:8px"></div>`};
if(typeof TITLES!=='undefined'){TITLES.help='Help';TITLES.learn='Learning';TITLES.skiprules='Never-bid rules'}

/* sentence case for ALL-CAPS buttons, keeping acronyms */
const AC=new Set(['BNB','EMD','PQ','TQ','RFP','T247','GEM','PBG','BG','JV','OCR','PDF','CA','ISO','AI','MSME','MSE','DD','PBQ','NIT','LOA','WO','CC','GST','PAN','UDYAM','URL','ID','IT','GIS','SOW','PPT','XLS','OK','MOU','NIC','MIS','EOI','RFQ','WHATSAPP','SMC','AMC','NHAI','GMAIL','EXCEL','WORD','DRIVE','CLAUDE','NOVA','NASCENT','CHROME','GOOGLE']);
const fixw=w=>{if(/[0-9\/@_.-]/.test(w.replace(/[.:,·]$/,'')))return w;const b=w.replace(/[^A-Z0-9]/g,'');const PN={WHATSAPP:'WhatsApp',GEM:'GeM',GMAIL:'Gmail',EXCEL:'Excel',WORD:'Word',DRIVE:'Drive',CLAUDE:'Claude',NOVA:'Nova',NASCENT:'Nascent',CHROME:'Chrome',GOOGLE:'Google'};if(AC.has(b))return PN[b]?w.replace(b,PN[b]):w;return w.toLowerCase()};
function sentence(root){(root||document).querySelectorAll('#view button,#view .btn,#sbody button,#sbody .btn,#view .lbl').forEach(el=>{const w=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);let n,first=true;while(n=w.nextNode()){const t=n.nodeValue;if(!/[A-Z]{3}/.test(t)||/[a-z]/.test(t))continue;let s=t.split(/(\s+)/).map(fixw).join('');if(first)s=s.replace(/^(\W*)([a-z])/,(m,p,c)=>p+c.toUpperCase());first=false;n.nodeValue=s}})}
window.sentence=sentence;new MutationObserver(()=>{clearTimeout(window._sc);window._sc=setTimeout(()=>sentence(),40)}).observe(document.body,{childList:true,subtree:true});
/* refresh hook */
const _rf=App.refresh.bind(App);App.refresh=function(...a){const r=_rf(...a);try{document.body.classList.toggle('at-home',App.cur==='home');document.querySelectorAll('#nav button[data-v]').forEach(b=>b.classList.toggle('on',b.dataset.v===App.cur||(b.dataset.v==='tenders'&&['tenders','pipeline','tender','calendar'].includes(App.cur))||(b.dataset.v==='modules'&&!['home','tenders','pipeline','tender','calendar','inbox'].includes(App.cur))));
 const m=document.querySelector('meta[name=theme-color]');if(m)m.content=getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()||'#0E1014'}catch(e){}return r};
})();
