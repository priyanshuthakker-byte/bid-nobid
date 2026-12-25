/* Bid Desk v8 — 20 loaders used where they fit + ripple, haptics, tap-pill glide, magnetic button, search expand, success tick, page bar */
(function(){
const css=`
.ld{--c:var(--cy,#3FE0FF);display:inline-flex;align-items:center;justify-content:center;position:relative;width:56px;height:56px}
.ld i{display:block;position:absolute;background:var(--c)}
@keyframes ldb{0%,100%{transform:translateY(0)}50%{transform:translateY(-22px)}}@keyframes ldr{to{transform:rotate(360deg)}}@keyframes ldp{0%{transform:scale(.2);opacity:1}100%{transform:scale(1.4);opacity:0}}
@keyframes ldi{0%{left:-40%}100%{left:100%}}@keyframes lds{0%{background-position:-200px 0}100%{background-position:200px 0}}@keyframes lde{0%,100%{height:8px}50%{height:34px}}
@keyframes ldm{0%,100%{border-radius:4px;transform:rotate(0)}50%{border-radius:50%;transform:rotate(180deg)}}@keyframes ldl{0%{height:0}100%{height:100%}}@keyframes ldw{0%,100%{transform:scale(.4);opacity:.3}50%{transform:scale(1);opacity:1}}
@keyframes ldf{0%{transform:perspective(120px) rotateX(0) rotateY(0)}50%{transform:perspective(120px) rotateX(-180deg) rotateY(0)}100%{transform:perspective(120px) rotateX(-180deg) rotateY(-180deg)}}
@keyframes ldt{0%,60%,100%{transform:translateY(0);opacity:.4}30%{transform:translateY(-8px);opacity:1}}@keyframes ldo{0%,100%{opacity:.15}50%{opacity:1}}@keyframes ldpc{from{width:0}to{width:100%}}
@keyframes ldbat{0%{width:0}100%{width:calc(100% - 6px)}}@keyframes ldinf{to{offset-distance:100%}}@keyframes ldch{0%,100%{transform:translate(0,0)}25%{transform:translate(20px,0)}50%{transform:translate(20px,20px)}75%{transform:translate(0,20px)}}
.ld-ball i{width:14px;height:14px;border-radius:50%;animation:ldb .6s ease-in-out infinite}
.ld-arc i,.ld-grad i{inset:6px;border-radius:50%;background:none;border:4px solid transparent;border-top-color:var(--c);animation:ldr .8s linear infinite}
.ld-grad i{border:none;background:conic-gradient(from 0deg,transparent,var(--c));-webkit-mask:radial-gradient(circle,transparent 55%,#000 57%);mask:radial-gradient(circle,transparent 55%,#000 57%)}
.ld-dots i,.ld-type i{width:10px;height:10px;border-radius:50%;position:relative;margin:0 3px}.ld-dots i{animation:ldb .6s infinite}.ld-type i{animation:ldt 1.2s infinite}
.ld-dots i:nth-child(2),.ld-type i:nth-child(2){animation-delay:.15s}.ld-dots i:nth-child(3),.ld-type i:nth-child(3){animation-delay:.3s}
.ld-pulse i{inset:8px;border-radius:50%;background:none;border:3px solid var(--c);animation:ldp 1.4s infinite}.ld-pulse i:nth-child(2){animation-delay:.7s}
.ld-bar{width:100%;height:4px;overflow:hidden;background:rgba(63,224,255,.15);border-radius:2px}.ld-bar i{height:100%;width:40%;animation:ldi 1.1s ease-in-out infinite;border-radius:2px}
.ld-skel{width:100%;height:54px}.ld-skel i{inset:0;border-radius:10px;background:linear-gradient(90deg,#132238 0,#1E3654 50%,#132238 100%);background-size:400px 100%;animation:lds 1.2s infinite}
.ld-orbit i{width:10px;height:10px;border-radius:50%;top:0;left:23px;transform-origin:5px 28px;animation:ldr 1s linear infinite}.ld-orbit:before{content:'';position:absolute;inset:14px;border-radius:50%;background:var(--c);opacity:.25}
.ld-eq i{position:relative;width:6px;height:8px;flex:none;margin:0 2px;border-radius:3px;animation:lde .9s ease-in-out infinite;align-self:center}.ld-eq i:nth-child(2){animation-delay:.15s}.ld-eq i:nth-child(3){animation-delay:.3s}.ld-eq i:nth-child(4){animation-delay:.45s}
.ld-morph i{width:28px;height:28px;animation:ldm 1.4s ease-in-out infinite}
.ld-liquid{width:30px;height:46px;border:3px solid var(--c);border-radius:0 0 10px 10px;overflow:hidden;align-items:flex-end}.ld-liquid i{position:relative;width:100%;animation:ldl 2s ease-in-out infinite alternate;opacity:.8}
.ld-grid{display:inline-grid;grid-template-columns:repeat(3,12px);gap:5px;width:auto;height:auto}.ld-grid i{position:relative;width:12px;height:12px;border-radius:3px;animation:ldw 1.2s infinite}
.ld-inf{width:72px}.ld-inf i{width:10px;height:10px;border-radius:50%;offset-path:path('M36 28 C 50 8, 70 8, 70 28 C 70 48, 50 48, 36 28 C 22 8, 2 8, 2 28 C 2 48, 22 48, 36 28');animation:ldinf 1.6s linear infinite;left:0;top:0}.ld-inf i:nth-child(2){animation-delay:-.1s;opacity:.6}.ld-inf i:nth-child(3){animation-delay:-.2s;opacity:.3}
.ld-flip i{width:28px;height:28px;animation:ldf 1.2s infinite ease-in-out}
.ld-spoke i{width:4px;height:14px;left:26px;top:2px;border-radius:2px;transform-origin:2px 26px;animation:ldo 1s linear infinite}
.ld-pct{width:100%;flex-direction:column;align-items:stretch;height:auto;gap:4px}.ld-pct b{font:700 12px Orbitron,sans-serif;color:var(--c);text-align:right}.ld-pct span{height:6px;background:rgba(63,224,255,.15);border-radius:3px;overflow:hidden;display:block}.ld-pct span i{position:relative;height:100%;width:0;border-radius:3px;transition:width .3s}
.ld-chase i{width:16px;height:16px;left:10px;top:10px;border-radius:3px;animation:ldch 1.6s ease-in-out infinite}.ld-chase i:nth-child(2){animation-delay:-.8s;opacity:.6}
.ld-shim{background:linear-gradient(90deg,#7FA3C7 0,#fff 50%,#7FA3C7 100%);background-size:200px 100%;-webkit-background-clip:text;background-clip:text;color:transparent!important;animation:lds 1.6s linear infinite}
.ld-bat{width:56px;height:26px;border:3px solid var(--c);border-radius:5px;justify-content:flex-start}.ld-bat:after{content:'';position:absolute;right:-8px;top:6px;width:4px;height:8px;background:var(--c);border-radius:0 2px 2px 0}.ld-bat i{position:relative;left:0;height:calc(100% - 6px);margin:3px;border-radius:2px;animation:ldbat 1.6s steps(4) infinite}
#busy{position:fixed;inset:0;z-index:90;display:none;align-items:center;justify-content:center;background:rgba(5,12,22,.72);backdrop-filter:blur(4px)}#busy.on{display:flex}#busy .bx{background:#0D1B2E;border:1px solid rgba(63,224,255,.3);border-radius:18px;padding:22px 26px;min-width:220px;display:flex;flex-direction:column;align-items:center;gap:14px;box-shadow:0 0 40px rgba(63,224,255,.15)}
.tick{width:56px;height:56px}.tick circle{stroke:#4ADE80;stroke-width:4;fill:none;stroke-dasharray:166;stroke-dashoffset:166;animation:tk .5s ease forwards}.tick path{stroke:#4ADE80;stroke-width:5;fill:none;stroke-linecap:round;stroke-dasharray:48;stroke-dashoffset:48;animation:tk .3s .45s ease forwards}@keyframes tk{to{stroke-dashoffset:0}}
#pbar{position:fixed;top:0;left:0;right:0;height:3px;z-index:95;overflow:hidden;pointer-events:none;opacity:0;transition:opacity .2s}#pbar.on{opacity:1}#pbar i{position:absolute;height:100%;width:40%;background:linear-gradient(90deg,transparent,#3FE0FF,#FF8A3D);animation:ldi .7s ease-in-out infinite}
.rip{position:absolute;border-radius:50%;background:rgba(255,255,255,.28);transform:scale(0);animation:rp .55s ease-out forwards;pointer-events:none}@keyframes rp{to{transform:scale(4);opacity:0}}
#nav{position:relative}#navpill{position:absolute;bottom:6px;height:3px;border-radius:2px;background:linear-gradient(90deg,#3FE0FF,#FF8A3D);transition:left .35s cubic-bezier(.5,1.6,.4,1),width .35s;pointer-events:none}
#gsearch{transition:max-height .3s ease,opacity .25s;overflow:hidden}
.btn{transition:transform .15s cubic-bezier(.3,1.6,.5,1)}
.ldgal{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.ldgal div{display:flex;flex-direction:column;align-items:center;gap:4px;padding:8px 2px;border-radius:12px;border:1px solid rgba(63,224,255,.15);font-size:10px;color:#7FA3C7;text-align:center}.ldgal div.on{border-color:#FF8A3D;color:#FF8A3D}
@media (prefers-reduced-motion:reduce){.ld *,.ld:before{animation-duration:3s!important}.rip{display:none}}`;
const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
const N={ball:['Bouncing ball',1],arc:['Spinner arc',1],dots:['Bouncing dots',3],pulse:['Pulse rings',2],bar:['Indeterminate bar',1],skel:['Skeleton shimmer',1],orbit:['Orbit',1],eq:['Equalizer bars',4],morph:['Square morph',1],liquid:['Liquid fill',1],grid:['Dot grid wave',9],inf:['Infinity trail',3],flip:['Flipping square',1],grad:['Gradient ring',1],type:['Typing dots',3],spoke:['Spoke spinner',12],pct:['Percent bar',0],chase:['Chasing squares',2],shim:['Text shimmer',0],bat:['Battery charge',1]};
window.LD=(k)=>{if(k==='pct')return `<span class="ld ld-pct"><b>0%</b><span><i></i></span></span>`;if(k==='shim')return `<span class="ld-shim" style="font:700 14px Orbitron,sans-serif">BID DESK</span>`;
 const n=N[k]?.[1]||1;let h='';for(let i=0;i<n;i++){let s='';if(k==='grid')s=`animation-delay:${((i%3)+Math.floor(i/3))*.12}s`;if(k==='spoke')s=`transform:rotate(${i*30}deg);animation-delay:${-1+i/12}s`;h+=`<i style="${s}"></i>`}return `<span class="ld ld-${k}">${h}</span>`};
/* busy overlay with the right loader + success tick */
const B=document.createElement('div');B.id='busy';B.innerHTML='<div class="bx"><div id="bxl"></div><div id="bxt" class="ld-shim" style="font-size:14px;font-weight:600"></div></div>';document.body.appendChild(B);
const P=document.createElement('div');P.id='pbar';P.innerHTML='<i></i>';document.body.appendChild(P);
let tmr;window.busy=(text,k)=>{clearTimeout(tmr);document.getElementById('bxl').innerHTML=LD(k||S.settings.loader||'grad');document.getElementById('bxt').textContent=text||'Working…';B.classList.add('on')};
busy.pct=(p,text)=>{const e=B.querySelector('.ld-pct');if(e){e.querySelector('b').textContent=Math.round(p)+'%';e.querySelector('span i').style.width=p+'%'}if(text)document.getElementById('bxt').textContent=text};
busy.done=(text)=>{document.getElementById('bxl').innerHTML='<svg class="tick" viewBox="0 0 56 56"><circle cx="28" cy="28" r="25"/><path d="M16 29l8 8 16-17"/></svg>';const t=document.getElementById('bxt');t.className='';t.textContent=text||'Done';hap(20);tmr=setTimeout(()=>{B.classList.remove('on');t.className='ld-shim'},900)};
busy.off=()=>B.classList.remove('on');
const wrap=(obj,key,text,k,okText)=>{const f=obj&&obj[key];if(typeof f!=='function')return;obj[key]=async function(...a){busy(typeof text==='function'?text(...a):text,k);try{const r=await f.apply(this,a);busy.done(okText);return r}catch(e){busy.off();throw e}}};
wrap(window.Smart,'run','Reading the RFP…','type','RFP read');
wrap(window,'packZip','Packing tender files…','bat','File pack ready');
['tracker','worklog','monthly','queries'].forEach(k=>wrap(window.Rep,k,'Building Excel…','pct','Excel ready'));
wrap(window.Rep,'backup','Saving backup…','liquid','Backup saved');
if(window.Rep&&Rep.tracker){const _t=Rep.tracker;Rep.tracker=async function(...a){let p=0;const iv=setInterval(()=>busy.pct(p=Math.min(95,p+9)),120);try{return await _t.apply(this,a)}finally{clearInterval(iv);busy.pct(100)}}}
const _sd=Imp.seed.bind(Imp);Imp.seed=async function(...a){busy('Loading data…','grid');try{const r=await _sd(...a);busy.done('Loaded');return r}catch(e){busy.off();throw e}};
const _lr=window.doRefresh;if(_lr)window.doRefresh=async function(...a){P.classList.add('on');try{return await _lr.apply(this,a)}finally{setTimeout(()=>P.classList.remove('on'),300)}};
if(window.Nova&&Nova.listen){const _nl=Nova.listen.bind(Nova);Nova.listen=function(...a){toast(LD('eq')+' <b style="margin-left:8px">Listening…</b>',3500);return _nl(...a)}}
/* page bar on navigation */
const _go=App.go.bind(App);App.go=function(...a){P.classList.add('on');const r=_go(...a);setTimeout(()=>P.classList.remove('on'),260);setTimeout(pill,30);return r};
/* haptics */
const hap=ms=>{if(S.settings.haptic!==false&&navigator.vibrate)try{navigator.vibrate(ms||8)}catch(e){}};window.hap=hap;
/* ripple + haptic on taps */
document.addEventListener('pointerdown',e=>{const el=e.target.closest('.btn,.chip,.card,nav button,.mod');if(!el)return;hap(6);const r=el.getBoundingClientRect(),d=Math.max(r.width,r.height);const s=document.createElement('span');s.className='rip';s.style.cssText=`width:${d}px;height:${d}px;left:${e.clientX-r.left-d/2}px;top:${e.clientY-r.top-d/2}px`;if(getComputedStyle(el).position==='static')el.style.position='relative';el.style.overflow='hidden';el.appendChild(s);setTimeout(()=>s.remove(),600)},{passive:true});
/* magnetic primary buttons (mouse / laptop) */
document.addEventListener('pointermove',e=>{if(e.pointerType!=='mouse')return;document.querySelectorAll('.btn:not(.btn2)').forEach(b=>{const r=b.getBoundingClientRect(),cx=r.left+r.width/2,cy=r.top+r.height/2,dx=e.clientX-cx,dy=e.clientY-cy;const near=Math.abs(dx)<r.width/2+30&&Math.abs(dy)<r.height/2+30;b.style.transform=near?`translate(${dx*.12}px,${dy*.25}px)`:''})},{passive:true});
/* tap-pill glide under bottom nav */
function pill(){const nav=document.getElementById('nav');if(!nav)return;let p=document.getElementById('navpill');if(!p){p=document.createElement('i');p.id='navpill';nav.appendChild(p)}const a=nav.querySelector('.on,[aria-current="page"],.act');if(!a){p.style.width='0';return}const r=a.getBoundingClientRect(),n=nav.getBoundingClientRect();p.style.left=(r.left-n.left+r.width*.3)+'px';p.style.width=(r.width*.4)+'px'}
window.addEventListener('resize',pill);setTimeout(pill,500);
/* text shimmer on AI cards while new */
setInterval(()=>document.querySelectorAll('.aicard .lbl:not(.ld-shim)').forEach(l=>{l.classList.add('ld-shim')}),1500);
/* skeleton on first paint of lists */
const _ref=App.refresh?.bind(App);
/* loader gallery + settings */
TITLES.loaders='Loaders';
V.loaders=()=>`<div class="aicard"><span class="lbl">20 LOADING ANIMATIONS</span><div class="mu">Each job uses the one that fits it: Smart read = typing dots, file pack = battery charge, Excel = percent bar, backup = liquid fill, data load = dot grid wave, voice = equalizer, page change = top bar, refresh = gradient bar. Tap one to make it your default for other jobs.</div></div>
 <div class="hud"><div class="ldgal">${Object.entries(N).map(([k,[l]])=>`<div class="${(S.settings.loader||'grad')===k?'on':''}" onclick="S.settings.loader='${k}';save('settings');App.refresh();busy('Preview: ${l}','${k}');setTimeout(()=>busy.done('${l} set'),1400)">${LD(k)}<span>${l}</span></div>`).join('')}</div></div>
 <div class="hud col"><div class="row"><span>Vibrate on tap (haptics)</span>${sw(S.settings.haptic!==false,"v=>{S.settings.haptic=v;save('settings')}")}</div></div>`;
const _set=V.settings;V.settings=()=>_set()+`<div class="hud card row" onclick="App.go('loaders')"><span>${LD('grad').replace('56px','30px')}</span><span style="flex:1"><b>Loaders &amp; feel</b><div class="mu">20 loading animations, vibration on tap</div></span></div>`;
})();
