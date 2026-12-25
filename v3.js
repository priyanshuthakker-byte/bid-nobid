/* Bid Desk v3 — everyday app basics: pull-to-refresh, refresh button, update banner, offline banner, undo,
   swipe actions, scroll-to-top, hide-on-scroll nav, saved view state, recent searches, share, app badge,
   first-run tour, help & what's new, text size, report a problem, relative times, copy on tap */
(function(){
const css=document.createElement('style');css.textContent=`
#ptr{position:fixed;left:50%;top:70px;transform:translate(-50%,-60px);z-index:7;width:44px;height:44px;border-radius:22px;background:#0A1E36;border:1px solid var(--cy);display:flex;align-items:center;justify-content:center;color:var(--cy);font-size:20px;opacity:0;transition:opacity .2s}
#ptr.spin span{animation:sp .8s linear infinite;display:inline-block}
.banner{position:sticky;top:69px;z-index:6;margin:0;padding:10px 16px;font-size:13px;display:flex;justify-content:space-between;align-items:center;gap:8px}
.banner.off{background:#3A1F0F;color:#FFD0B0;border-bottom:1px solid var(--or)}.banner.up{background:#0E2E4A;color:var(--cy);border-bottom:1px solid var(--cy)}
#toTop{position:fixed;right:16px;bottom:96px;z-index:6;width:46px;height:46px;border-radius:23px;border:1px solid var(--cy);background:#0A1E36;color:var(--cy);font-size:20px}
nav.hid{transform:translateY(100%)}nav{transition:transform .25s}
.swipe-wrap{position:relative;overflow:hidden;border-radius:14px}.swipe-bg{position:absolute;inset:0;display:flex;justify-content:space-between;align-items:center;padding:0 18px;font-family:Orbitron;font-size:11px;letter-spacing:.08em;border-radius:14px}
.undo{display:flex;justify-content:space-between;align-items:center;gap:10px}.undo button{background:none;border:1px solid var(--or);color:var(--or);font-family:Orbitron;font-size:11px;padding:8px 12px;border-radius:8px}
.tour{text-align:center;display:flex;flex-direction:column;gap:12px;align-items:center}.tour .big{font-size:54px}
.dots{display:flex;gap:6px;justify-content:center}.dots i{width:8px;height:8px;border-radius:4px;background:#2A3F5C}.dots i.on{background:var(--cy);width:22px}
body.t-l{font-size:17px}body.t-l .mu{font-size:14px}body.t-l h1{font-size:24px}body.t-s{font-size:14px}body.t-s .mu{font-size:11px}`;document.head.appendChild(css);

/* ---- persist view state ---- */
try{const saved=JSON.parse(localStorage.getItem('bd.ls')||'{}');Object.assign(LS,saved)}catch(e){}
const persist=()=>{try{const{tab,...k}=LS;localStorage.setItem('bd.ls',JSON.stringify(k))}catch(e){}};
const _ref=App.refresh.bind(App);App.refresh=function(){_ref();persist();afterRender()};

/* ---- header: refresh button ---- */
const hb=document.querySelector('header .row');const rb=document.createElement('button');rb.className='ib';rb.setAttribute('aria-label','Refresh');rb.textContent='⟳';rb.onclick=()=>doRefresh(true);hb.insertBefore(rb,hb.firstChild);

/* ---- refresh: reload data, check app update ---- */
let lastRef=Date.now();
async function doRefresh(showMsg){rb.style.animation='sp .8s linear infinite';
 try{for(const c of[...COLS,'settings']){const v=await DB.get('kv',c);if(v)c==='settings'?Object.assign(S.settings,v):S[c]=v}await loadInbox();const r=await navigator.serviceWorker?.getRegistration();await r?.update()}catch(e){}
 lastRef=Date.now();App.refresh();rb.style.animation='';if(showMsg)toast('Refreshed · '+new Date().toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'}),2000)}
window.doRefresh=doRefresh;

/* ---- pull to refresh ---- */
const ptr=document.createElement('div');ptr.id='ptr';ptr.innerHTML='<span>⟳</span>';document.body.appendChild(ptr);
let y0=null,pull=0;
addEventListener('touchstart',e=>{if(scrollY<=0&&!$('sheet').classList.contains('open')&&!e.target.closest('.board,.chips,.tabs,input,textarea,select'))y0=e.touches[0].clientY;else y0=null},{passive:true});
addEventListener('touchmove',e=>{if(y0===null)return;pull=Math.max(0,e.touches[0].clientY-y0);if(pull>8){ptr.style.opacity=Math.min(1,pull/80);ptr.style.transform=`translate(-50%,${Math.min(pull,110)-60}px) rotate(${pull*3}deg)`}},{passive:true});
addEventListener('touchend',async()=>{if(y0===null)return;y0=null;if(pull>80){navigator.vibrate?.(10);ptr.classList.add('spin');ptr.style.transform='translate(-50%,10px)';await doRefresh(true);await new Promise(r=>setTimeout(r,300));ptr.classList.remove('spin')}ptr.style.opacity=0;ptr.style.transform='translate(-50%,-60px)';pull=0});

/* ---- banners: offline + update ready ---- */
const bn=document.createElement('div');document.body.insertBefore(bn,$('view'));
function banner(){if(!navigator.onLine){bn.className='banner off';bn.innerHTML='<span>⚠ Offline. Your data is safe on the phone; mail, Smart read and imports need internet.</span>';return}
 if(window._upd){bn.className='banner up';bn.innerHTML='<span>✦ New version of Bid Desk is ready.</span><button class="chip on" onclick="location.reload()">Update</button>';return}bn.className='hide';bn.innerHTML=''}
addEventListener('online',()=>{banner();toast('Back online',1800)});addEventListener('offline',banner);banner();
navigator.serviceWorker?.getRegistration().then(r=>{if(!r)return;const w=()=>{const n=r.installing||r.waiting;if(!n)return;n.addEventListener('statechange',()=>{if(n.state==='installed'&&navigator.serviceWorker.controller){window._upd=true;banner()}})};r.addEventListener('updatefound',w);if(r.waiting&&navigator.serviceWorker.controller){window._upd=true;banner()}});

/* ---- undo for moves, drops, deletes ---- */
function snap(){return JSON.stringify({tenders:S.tenders,emd:S.emd,contracts:S.contracts,...Object.fromEntries(Object.keys(SCH).map(c=>[c,S[c]]))})}
function offerUndo(label,before){const e=$('toast');e.innerHTML=`<div class="undo"><span>${label}</span><button id="undoBtn">UNDO</button></div>`;e.classList.remove('hide');clearTimeout(e._t);e._t=setTimeout(()=>e.classList.add('hide'),7000);
 $('undoBtn').onclick=async()=>{const d=JSON.parse(before);for(const k of Object.keys(d)){S[k]=d[k];await save(k)}e.classList.add('hide');App.refresh();toast('Undone',1500)}}
const wrap=(obj,name,label)=>{const f=obj[name];obj[name]=async function(...a){const b=snap();const r=await f.apply(this,a);offerUndo(typeof label==='function'?label(...a):label,b);return r}};
const _ms=window.moveStage;window.moveStage=async function(id,s){const b=snap();await _ms(id,s);if(s!=='Won')offerUndo(`${esc(id)} → ${s}`,b)};
wrap(Tri,'drop','Tender dropped');wrap(Tri,'snooze','Snoozed 3 days');wrap(App,'delItem','Deleted');wrap(App,'rowDel','Row removed');

/* ---- swipe actions on tender cards (lists) ---- */
function swipeable(el){if(el._sw||el.closest('.board'))return;el._sw=1;const id=el.dataset.tid;const w=document.createElement('div');w.className='swipe-wrap';el.parentNode.insertBefore(w,el);
 const bg=document.createElement('div');bg.className='swipe-bg';bg.innerHTML='<span style="color:var(--ok)">NEXT STAGE →</span><span style="color:var(--am)">← SNOOZE</span>';w.appendChild(bg);w.appendChild(el);el.style.position='relative';
 let x0=null,y0s=0,dx=0,lock=null;
 el.addEventListener('touchstart',e=>{x0=e.touches[0].clientX;y0s=e.touches[0].clientY;dx=0;lock=null},{passive:true});
 el.addEventListener('touchmove',e=>{if(x0===null)return;const mx=e.touches[0].clientX-x0,my=e.touches[0].clientY-y0s;if(lock===null&&(Math.abs(mx)>10||Math.abs(my)>10))lock=Math.abs(mx)>Math.abs(my)?'x':'y';if(lock!=='x')return;dx=mx;el.style.transform=`translateX(${dx}px)`;bg.style.background=dx>0?'rgba(108,255,176,.12)':'rgba(255,209,102,.12)'},{passive:true});
 el.addEventListener('touchend',async()=>{if(lock==='x'){el._lp=1;setTimeout(()=>el._lp=0,50);const t=T(id);el.style.transition='transform .2s';
  if(dx>90&&t){el.style.transform='translateX(110%)';navigator.vibrate?.(15);const nx=STAGES[Math.min(STAGES.indexOf(t.stage)+1,6)];setTimeout(()=>moveStage(id,nx),180)}
  else if(dx<-90&&t){el.style.transform='translateX(-110%)';navigator.vibrate?.(15);setTimeout(async()=>{await Tri.snooze(id)},180)}else el.style.transform='';setTimeout(()=>el.style.transition='',220)}x0=null})}

/* ---- scroll: to-top button, nav hide/show ---- */
const tt=document.createElement('button');tt.id='toTop';tt.className='hide';tt.setAttribute('aria-label','Back to top');tt.textContent='↑';tt.onclick=()=>scrollTo({top:0,behavior:'smooth'});document.body.appendChild(tt);
let ly=0;addEventListener('scroll',()=>{const y=scrollY;tt.classList.toggle('hide',y<700);$('nav').classList.toggle('hid',y>ly+6&&y>200);if(y<ly-6)$('nav').classList.remove('hid');ly=y},{passive:true});
document.querySelectorAll('#nav button[data-v]').forEach(b=>{const f=b.onclick;b.onclick=()=>{if(App.cur===b.dataset.v){scrollTo({top:0,behavior:'smooth'});doRefresh(false)}else f()}});

/* ---- global search: recent searches + enter = first result ---- */
const gq=$('gq');const rec=()=>{try{return JSON.parse(localStorage.getItem('bd.rec')||'[]')}catch(e){return[]}};
const _so=App.searchOpen.bind(App);App.searchOpen=function(){_so();if($('gsearch').classList.contains('hide'))return;const R=rec();if(R.length)$('gres').innerHTML='<div class="lbl" style="margin-top:6px">RECENT</div>'+R.map(q=>`<div class="card" style="padding:8px 0" onclick="$('gq').value=${esc(JSON.stringify(q))};App.gsearch()">⌕ ${esc(q)}</div>`).join('')+$('gres').innerHTML};
gq.addEventListener('keydown',e=>{if(e.key==='Enter'){const q=gq.value.trim();if(q){const R=[q,...rec().filter(x=>x!==q)].slice(0,8);localStorage.setItem('bd.rec',JSON.stringify(R))}$('gres').querySelector('.card')?.click()}});
gq.addEventListener('change',()=>{const q=gq.value.trim();if(q){const R=[q,...rec().filter(x=>x!==q)].slice(0,8);localStorage.setItem('bd.rec',JSON.stringify(R))}});

/* ---- share a tender to any app; long-press menu additions ---- */
window.shareT=async id=>{const t=T(id);const txt=`${t.id}${t.t247?' · T247 '+t.t247:''}\n${t.name||''}\n${t.client||''}\nVerdict: ${t.verdict} · Stage: ${t.stage}\nQuery: ${fmtD(t.qd)} · Closes: ${fmtD(t.due)}`;
 if(navigator.share){try{await navigator.share({title:t.name||t.id,text:txt})}catch(e){}}else{navigator.clipboard?.writeText(txt);toast('Copied, paste anywhere')}};
const _tm=window.tmenu;window.tmenu=function(id,x,y){const t=T(id);menu(x,y,[['Open',()=>App.go('tender',id)],['Share…',()=>shareT(id)],['Move to next stage',()=>moveStage(id,STAGES[Math.min(STAGES.indexOf(t.stage)+1,6)])],['Smart read',()=>Smart.forTender(id)],['Snooze 3 days',()=>Tri.snooze(id)],['WhatsApp heads',()=>Appr.share(id)],['Mail heads (draft)',()=>mail(t,'heads')],['Copy tender no.',()=>{navigator.clipboard?.writeText(t.id);toast('Copied '+esc(t.id),1500)}],[t.archived?'Unarchive':'Archive',async()=>{t.archived=!t.archived;await saveT(t,t.archived?'Archived':'Unarchived');App.refresh()}]])};

/* ---- after every render: swipe, badge, relative times, copy on tap ---- */
function ago(ms){const s=(Date.now()-ms)/1000;return s<60?'just now':s<3600?Math.floor(s/60)+' min ago':s<86400?Math.floor(s/3600)+' h ago':Math.floor(s/86400)+' d ago'}
window.ago=ago;
function afterRender(){if(App.cur!=='pipeline')document.querySelectorAll('#view [data-tid].card').forEach(swipeable);
 const red=alerts().filter(a=>a.lvl==='red').length;try{red?navigator.setAppBadge?.(red):navigator.clearAppBadge?.()}catch(e){}
 if(App.cur==='home'){const h=$('view').querySelector('.lbl');if(h&&!h.dataset.r){h.dataset.r=1;h.insertAdjacentHTML('beforeend',` · <span style="color:var(--mu)">updated ${ago(lastRef)}</span>`)}}
 if(App.cur==='tender'){const l=$('view').querySelector('.hud .lbl');if(l){l.style.cursor='pointer';l.title='Tap to copy';l.onclick=()=>{navigator.clipboard?.writeText(App.param);toast('Copied '+esc(App.param),1500)}}}
 banner()}

/* ---- help, what's new, text size, report a problem ---- */
TITLES.help='Help & what\'s new';
V.help=()=>`<div class="hud col"><div class="lbl">GESTURES</div>
 <div class="mu">• <b>Pull down</b> on any screen to refresh · <b>⟳</b> at the top does the same</div>
 <div class="mu">• <b>Swipe a tender right</b> → next stage · <b>swipe left</b> → snooze 3 days (Undo appears)</div>
 <div class="mu">• <b>Long-press a tender</b> → menu: share, Smart read, WhatsApp, mail, copy, archive</div>
 <div class="mu">• <b>Pipeline</b>: long-press and drag a card to another column</div>
 <div class="mu">• <b>Tap the tab you are on</b> → jump to top · <b>↑</b> button when far down</div>
 <div class="mu">• <b>‹ back</b> button or Android back → previous screen</div>
 <div class="mu">• <b>Hold</b> red buttons to delete (nothing is deleted by one tap)</div>
 <div class="mu">• <b>Tap the tender no.</b> on a tender page to copy it</div>
 <div class="mu">• <b>Long-press the Bid Desk icon</b> on your home screen → New tender, Smart read, Calendar, Inbox</div></div>
 <div class="hud col"><div class="lbl">NOVA VOICE</div><div class="mu">“What's due this week” · “Open 754112” · “Move 754112 to bid prep” · “Daily brief” · “Show conditional” · “Search Vadodara” · “Open vault”</div></div>
 <div class="hud col"><div class="lbl">WHAT'S NEW</div><div class="mu"><b>v3</b> · pull to refresh, refresh button, update and offline banners, undo, swipe actions, back button, scroll to top, recent searches, share, app badge, home-screen shortcuts, text size, help</div><div class="mu"><b>v2</b> · command-centre Home, tender HUD, Smart read (RFP → BNB), grouped modules, tasks, competitors, calendar, documents, approvals, Nascent data</div><div class="mu"><b>v1</b> · all modules, rules, voice, exports</div></div>
 <div class="hud col"><div class="lbl">TEXT SIZE</div><div class="chips">${['s','m','l'].map(z=>`<button class="chip ${(S.settings.text||'m')===z?'on':''}" onclick="S.settings.text='${z}';save('settings');document.body.classList.remove('t-s','t-l');if('${z}'!=='m')document.body.classList.add('t-${z}');App.refresh()">${{s:'Small',m:'Normal',l:'Large'}[z]}</button>`).join('')}</div></div>
 <button class="btn btn2" onclick="tour(0)">SHOW THE WELCOME TOUR</button>
 <button class="btn btn2" onclick="report()">REPORT A PROBLEM</button>`;
window.report=()=>{const d=`Bid Desk problem report\nScreen: ${App.cur} ${App.param||''}\nTenders: ${S.tenders.length} · Inbox: ${S.inbox.length}\nOnline: ${navigator.onLine}\nBrowser: ${navigator.userAgent}\nTime: ${new Date().toString()}\n\nWhat happened:\n`;location.href='mailto:?subject='+encodeURIComponent('Bid Desk problem')+'&body='+encodeURIComponent(d)};
const _mod=V.modules;V.modules=()=>_mod()+`<div class="sec">HELP</div><div class="grid2"><div class="hud card mod" onclick="App.go('help')">${ico('q')}<b style="font-size:14px">Help & what's new</b></div><div class="hud card mod" onclick="doRefresh(true)">${ico('bolt')}<b style="font-size:14px">Refresh now</b></div></div>`;
if(S.settings.text&&S.settings.text!=='m')document.body.classList.add('t-'+S.settings.text);

/* ---- first-run welcome tour ---- */
const SL=[['◉','Welcome to Bid Desk','Your whole bid work in one app: tenders, decisions, pre-bid, prep, submission and results.'],['⇪','Share any file in','From WhatsApp, Gmail, Files or the T247 app tap Share → Bid Desk. Smart read fills the tender for you.'],['🎙','Talk to Nova','Tap the glowing mic: “What\'s due this week?”, “Open 754112”, “Daily brief”.'],['↻','Pull down to refresh','Swipe tenders right for the next stage, left to snooze. Long-press for more. Undo is always there.']];
window.tour=i=>{if(i>=SL.length){closeSheet();S.settings.toured=true;save('settings');return}const[s,h,t]=SL[i];sheet(`<div class="tour"><div class="big">${s}</div><h1>${h}</h1><div class="mu" style="font-size:14px;line-height:1.5">${t}</div><div class="dots">${SL.map((_,j)=>`<i class="${j===i?'on':''}"></i>`).join('')}</div><button class="btn" onclick="tour(${i+1})">${i===SL.length-1?'START':'NEXT'}</button><button class="chip" onclick="tour(99)">Skip</button></div>`)};
setTimeout(()=>{if(!S.settings.toured&&!location.search)tour(0)},2500);
afterRender();
})();
