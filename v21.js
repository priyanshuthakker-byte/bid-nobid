/* Bid Desk v21 — Today screen + swipe verdicts · light theme + text size · on-phone AI summary */
(function(){
/* ===== TODAY SCREEN ===== */
V.today=()=>{const L=(window.top3?top3():[]);const done=S.settings.todayDone||{};const td=iso(Date.now());
 return `<div class="mu" style="margin-bottom:6px">One card per tender, most important first. Tap the big button to do the next step. Swipe a card <b style="color:var(--ok)">right = BID</b>, <b style="color:var(--bad)">left = NO-BID</b> (undo shows for 6 s).</div>
 ${L.length?L.map(({t,p},i)=>{const x=NEXT(t);const f=window.FIT?FIT(t):null;return`<div class="hud swc" data-sw="${esc(t.id)}" style="padding:14px 16px;margin:10px 0;position:relative;overflow:hidden">
  <div class="row" style="justify-content:space-between"><span class="mu" style="font-size:11.5px">#${i+1} · ${esc(t.id)} · ${esc(t.stage||'')}</span>${p.n?`<span style="font:700 12px Inter;color:${p.n[1]<=2?'var(--or)':'var(--mu)'}">${esc(p.n[0])} ${p.n[1]===0?'today':p.n[1]+'d'}</span>`:''}</div>
  <b style="display:block;font-size:15px;line-height:1.3;margin:4px 0" onclick="App.go('tender','${esc(t.id)}')">${esc(t.short||t.name||t.id)}</b><span class="mu" style="font-size:12.5px">${esc(t.client||'')}${t.value?' · ₹'+(+t.value).toFixed(1)+' Cr':''}</span>
  ${f?`<div class="ft">${f.tags.slice(0,4).map(g=>`<span class="${g.k}">${esc(g.t)}</span>`).join('')}<span class="${f.win>=50?'ok':f.win>=30?'warn':'bad'}">win ${f.win}%</span></div>`:''}
  <button class="btn" style="margin-top:12px" onclick="${x.go}">${esc(x.t)}</button></div>`}).join(''):'<div class="hud mu">Nothing needs action right now. 🎉</div>'}`};
/* swipe on Today and Tenders list cards */
function bindSwipe(){if(!['today','tenders','find'].includes(App.cur))return;document.querySelectorAll('#view [data-sw],#view .card[data-tid]').forEach(el=>{if(el._sw)return;el._sw=1;let x0,y0,dx=0,on=false,lock=null;
 el.addEventListener('touchstart',e=>{const t=e.touches[0];x0=t.clientX;y0=t.clientY;dx=0;on=true;lock=null;el.style.transition='none'},{passive:true});
 el.addEventListener('touchmove',e=>{if(!on)return;const t=e.touches[0];const ddx=t.clientX-x0,ddy=t.clientY-y0;if(lock===null&&(Math.abs(ddx)>10||Math.abs(ddy)>10))lock=Math.abs(ddx)>Math.abs(ddy)*1.4?'x':'y';if(lock!=='x')return;dx=ddx;el.style.transform=`translateX(${dx}px) rotate(${dx/40}deg)`;el.style.boxShadow=dx>0?`inset 6px 0 0 var(--ok)`:`inset -6px 0 0 var(--bad)`},{passive:true});
 el.addEventListener('touchend',()=>{if(!on)return;on=false;el.style.transition='transform .25s';const id=el.dataset.sw||el.dataset.tid;
  if(lock==='x'&&Math.abs(dx)>95){el.style.transform=`translateX(${dx>0?600:-600}px)`;hap&&hap(20);setTimeout(()=>Swipe.set(id,dx>0?'BID':'NO-BID'),220)}else{el.style.transform='';el.style.boxShadow=''}});})}
window.Swipe={async set(id,v){const t=T(id);if(!t)return;const prev={verdict:t.verdict,verdictBy:t.verdictBy,stage:t.stage};t.verdict=v;t.verdictBy='you';if(t.stage==='Screening')t.stage='Decided';await saveT(t,`Swiped: ${v}`);App.refresh();
  const u=document.createElement('div');u.className='undo';u.innerHTML=`${v==='BID'?'✓ BID':'✗ NO-BID'}: ${esc((t.short||t.name||id).slice(0,34))} <button>UNDO</button>`;document.body.appendChild(u);u.querySelector('button').onclick=async()=>{Object.assign(t,prev);await saveT(t,'Swipe undone');u.remove();App.refresh()};setTimeout(()=>u.remove(),6000)}};
/* ===== THEME + TEXT SIZE ===== */
const css=document.createElement('style');css.textContent=`
.undo{position:fixed;left:12px;right:12px;bottom:92px;z-index:9999;background:#111a2b;color:#fff;border-radius:16px;padding:12px 14px;display:flex;align-items:center;justify-content:space-between;font:600 13px Inter;box-shadow:0 10px 30px rgba(0,0,0,.4)}.undo button{background:none;border:none;color:#43E0FF;font:800 13px Inter}
html.light{--bg:#F4F6FB;--card:rgba(255,255,255,.92);--card2:#fff;--line:rgba(15,30,60,.10);--tx:#0E1A2E;--mu:#5B6B82;--cy:#0A84C6;--vi:#5B47E0;--or:#D9620B;--ok:#13895B;--am:#B7791F;--bad:#D1344F;--pn:#fff;--ln:rgba(15,30,60,.15)}
html.light body{background:var(--bg)!important;background-image:none!important;color:var(--tx)}
html.light #scan,html.light .h-orb:after{display:none}
html.light .hud,html.light .card,html.light .bx,html.light .h-brief,html.light details.acc,html.light .bcol{background:#fff!important;border-color:var(--line)!important;box-shadow:0 1px 2px rgba(15,30,60,.06),0 6px 18px rgba(15,30,60,.05)!important;color:var(--tx)}
html.light header#top,html.light #top{background:rgba(244,246,251,.92)!important}
html.light #nav{background:rgba(255,255,255,.95)!important;border-color:var(--line)!important}html.light #nav button{color:var(--mu)}html.light #nav button.on{color:var(--cy)}
html.light .chip,html.light .pill,html.light .ib,html.light .h-search,html.light input,html.light select,html.light textarea{background:#fff!important;color:var(--tx)!important;border-color:var(--ln)!important}
html.light #sheet,html.light .sheet,html.light #side,html.light .side{background:#fff!important;color:var(--tx)}
html.light .ft span{background:#EEF2F8!important;color:var(--tx)}html.light .ft .ok{color:var(--ok)!important}html.light .ft .bad{color:var(--bad)!important}html.light .ft .warn{color:var(--am)!important}
html.light .btn{color:#fff}html.light .btn2{color:var(--tx)}
html.light .mu,html.light small{color:var(--mu)}html.light b,html.light h1,html.light .h-hi{color:var(--tx)}
`;document.head.appendChild(css);
window.Look={apply(){const s=S.settings;let th=s.theme||'dark';if(th==='auto')th=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';document.documentElement.classList.toggle('light',th==='light');document.body.style.zoom=s.textSize||1;
  document.querySelector('meta[name=theme-color]')?.setAttribute('content',th==='light'?'#F4F6FB':'#060A12')},
 set(k,v){S.settings[k]=v;save('settings');Look.apply();App.refresh()}};
/* ===== ON-PHONE AI SUMMARY (Chrome built-in AI, no tokens, no internet) ===== */
window.PhoneAI={async state(){try{if('Summarizer' in self){const a=await Summarizer.availability();return a}if(self.ai&&ai.summarizer){const c=await ai.summarizer.capabilities();return c.available}}catch(e){}return'unavailable'},
 async summarize(text,ctx){if('Summarizer' in self){const s=await Summarizer.create({type:'key-points',format:'plain-text',length:'medium',sharedContext:ctx||'Indian government tender (RFP) for an IT / GIS company'});const r=await s.summarize(text);s.destroy&&s.destroy();return r}
  if(self.ai&&ai.summarizer){const s=await ai.summarizer.create({type:'key-points'});return await s.summarize(text)}throw new Error('not available')},
 offline(t){/* the app's own extract when on-phone AI is not on this phone */const L=[];const add=(k,v)=>{if(v)L.push('• '+k+': '+v)};add('Client',t.client);add('Closes',t.due&&fmtD(t.due));add('Queries by',t.qd&&fmtD(t.qd));add('Pre-bid meeting',t.pbm&&fmtD(t.pbm));add('Value',t.value&&'₹'+t.value+' Cr');add('EMD',t.emd&&'₹'+(+t.emd).toLocaleString('en-IN'));add('JV / consortium',t.jvAllowed);add('Period',t.period);
  (t.pq||[]).slice(0,6).forEach(p=>L.push('• PQ – '+(p.c||'')+': '+String(p.req||'').slice(0,110)+(p.st?' ['+p.st+']':'')));return L.join('\n')},
 async run(id){const t=T(id);const st=await this.state();let out,how;
  if(st==='available'||st==='readily'){busy('✨ On-phone AI is reading…');try{const src=[t.name,t.client,(t.rfpText||'').replace(/\[p\.\d+\]/g,' ').slice(0,12000)].join('\n');out=await this.summarize(src);how='On-phone AI (Gemini Nano in Chrome) · no tokens, nothing leaves the phone';busy.done('Done')}catch(e){busy.off();out=this.offline(t);how='Quick summary from the app (on-phone AI failed: '+e.message+')'}}
  else{out=this.offline(t);how=st==='downloadable'||st==='after-download'||st==='downloading'?'On-phone AI can be downloaded on this phone: turn it on in Settings → On-phone AI. Until then, the app\'s own summary:':'On-phone AI is not on this phone / Chrome yet, so this is the app\'s own summary.'}
  t.aiSum={at:Date.now(),text:out};await saveT(t);sheet(`<b style="font-size:16px">✨ Quick summary</b><div class="mu" style="font-size:11.5px">${esc(how)}</div><pre style="white-space:pre-wrap;font:500 13px/1.5 Inter,system-ui;margin:8px 0">${esc(out)}</pre><button class="btn btn2" onclick="navigator.clipboard.writeText(T('${esc(id)}').aiSum.text);toast('Copied')">📋 COPY</button>`)},
 async enable(){try{if(!('Summarizer' in self))return toast('This Chrome has no on-phone AI yet. Keep Chrome updated; the button starts working by itself when it arrives.',7000);busy('Downloading on-phone AI model (one time, Wi-Fi)…');const s=await Summarizer.create({monitor(m){m.addEventListener('downloadprogress',e=>busy.pct&&busy.pct(Math.round(e.loaded*100)))}});s.destroy&&s.destroy();busy.done('On-phone AI ready');App.refresh()}catch(e){busy.off();toast('Not possible on this phone: '+e.message,7000)}}};
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t||!t.rfpText)return h;return h.replace('<div class="hud col" data-acc="✅','<div class="row" style="gap:8px;margin:6px 0"><button class="chip" onclick="PhoneAI.run(\''+esc(id)+'\')">✨ Quick summary</button></div><div class="hud col" data-acc="✅')};
const _set=V.settings;V.settings=(...a)=>{const s=S.settings;const th=s.theme||'dark',ts=s.textSize||1;const b=(k,v,l,cur)=>`<button class="chip" style="${cur?'border-color:var(--cy);color:var(--cy)':''}" onclick="Look.set('${k}',${typeof v==='string'?`'${v}'`:v})">${l}</button>`;
 return `<div class="hud col"><b>🎨 Look</b><div class="lbl">THEME</div><div class="row" style="gap:6px;flex-wrap:wrap">${b('theme','dark','🌙 Dark',th==='dark')}${b('theme','light','☀ Light',th==='light')}${b('theme','auto','◐ Auto (phone)',th==='auto')}</div>
 <div class="lbl" style="margin-top:8px">TEXT SIZE</div><div class="row" style="gap:6px;flex-wrap:wrap">${b('textSize',1,'A Normal',ts==1)}${b('textSize',1.12,'A+ Large',ts==1.12)}${b('textSize',1.25,'A++ Extra large',ts==1.25)}</div></div>
 <div class="hud col"><b>✨ On-phone AI</b><div class="mu">Chrome's built-in Gemini Nano writes the Quick summary on the phone itself: free, no tokens, works offline. Only some newer phones / Chrome versions have it; if yours doesn't, the app shows its own summary instead.</div><div class="row" style="gap:8px"><span class="tag info" id="pai">checking…</span><button class="chip" onclick="PhoneAI.enable()">Turn on / download</button></div></div>`+_set(...a)};
const _rf=App.refresh.bind(App);App.refresh=function(...a){const r=_rf(...a);setTimeout(()=>{bindSwipe();const p=document.getElementById('pai');if(p)PhoneAI.state().then(s=>{p.textContent={available:'Ready on this phone',readily:'Ready on this phone',downloadable:'Can be downloaded',downloading:'Downloading…','after-download':'Can be downloaded',unavailable:'Not on this phone yet',no:'Not on this phone yet'}[s]||String(s)})},30);return r};
Look.apply();
})();
