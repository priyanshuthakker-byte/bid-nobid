/* Bid Desk v7 — LEARNS from your own decisions (stage moves, heads said, verdict changes) and improves its fit score */
(function(){
const STOP=new Set('the and for with from that this under into tender rfp bid bids work works services service supply selection agency agencies appointment department dept office government govt state district limited ltd pvt private of to in on at by an a or e-tender etender notice request proposal attempt call retender re-tender year years 2025 2026 2027 phase'.split(' '));
const tok=t=>[...new Set([t.name,t.client,t.cat,t.state].join(' ').toLowerCase().replace(/[^a-z0-9 ]/g,' ').split(/\s+/).filter(w=>w.length>3&&!STOP.has(w)&&!/^\d+$/.test(w)))];
const POS=['Pre-bid','Bid prep','Submitted','Won','Lost'];
const label=t=>{const h=(t.heads||[]).slice(-1)[0];if(h&&h.k==='drop')return 0;if(h&&(h.k==='go'||h.k==='q'))return 1;if(POS.includes(t.stage)||t.submit?.date)return 1;if(t.stage==='Dropped'&&!/closing date passed/i.test(t.dropReason||''))return 0;if(t.verdict==='NO-BID'&&t.verdictBy==='me')return 0;return null};
let M=null;
function train(){const m={p:{},n:{},np:0,nn:0,at:Date.now()};for(const t of S.tenders){const y=label(t);if(y===null)continue;const w=tok(t);y?m.np++:m.nn++;const d=y?m.p:m.n;w.forEach(x=>d[x]=(d[x]||0)+1)}M=m;S.settings.ml={np:m.np,nn:m.nn,at:m.at};return m}
function prob(t){if(!M)train();const N=M.np+M.nn;if(N<20||!M.np||!M.nn)return null;const V=new Set([...Object.keys(M.p),...Object.keys(M.n)]).size||1;let lp=Math.log(M.np/N),ln=Math.log(M.nn/N);const used=[];
 for(const w of tok(t)){const a=M.p[w]||0,b=M.n[w]||0;if(a+b<2)continue;used.push([w,a,b]);lp+=Math.log((a+1)/(M.np+V*.02+1));ln+=Math.log((b+1)/(M.nn+V*.02+1))}
 if(!used.length)return null;const p=1/(1+Math.exp(ln-lp));used.sort((x,y)=>(y[1]+y[2])-(x[1]+x[2]));return{p,used:used.slice(0,4),N}}
window.Learn={train,prob};
/* blend into fit score */
const _sc=window.screen;window.screen=function(t){const r=_sc(t);const L=prob(t);if(!L)return r;const lp=Math.round(L.p*100);
 r.why.push(`Learned from your ${L.N} past decisions: you went ahead on ${lp}% of similar tenders (${L.used.map(u=>u[0]).join(', ')})`);
 if(!/does not bid/.test(r.why.join(' '))){r.score=Math.round(r.score*.6+lp*.4);if(r.v!=='CONDITIONAL'||!/JV or consortium/.test(r.why.join(' ')))r.v=r.score>=70?'BID':r.score>=40?'CONDITIONAL':'NO-BID'}
 r.learned=lp;return r};
/* track agreement: app's suggestion vs what really happened */
function stats(){let ok=0,n=0;S.tenders.forEach(t=>{const y=label(t);if(y===null||!t.appVerdict)return;n++;if((t.appVerdict!=='NO-BID')===!!y)ok++});return{ok,n}}
const _sv=window.saveT;window.saveT=async function(t,w){if(t&&!t.appVerdict&&t.verdict&&t.verdict!=='NEW')t.appVerdict=t.verdict;return _sv(t,w)};
const _ms=window.moveStage;window.moveStage=async function(id,s){await _ms(id,s);train();save('settings')};
const _hs=HeadsSaid.save.bind(HeadsSaid);HeadsSaid.save=async function(id){await _hs(id);train();save('settings')};
const _vd=App.verdict?.bind(App);if(_vd)App.verdict=function(id,v,...a){const t=T(id);if(t){t.verdictBy='me';if(!t.appVerdict)t.appVerdict=t.verdict}const r=_vd(id,v,...a);train();return r};
/* other learned habits */
function habits(){const H=[];const rep=S.tenders.flatMap(t=>(t.heads||[]).map(h=>({t,h})));
 const lag=S.tenders.filter(t=>t.sentHeads&&(t.heads||[]).length).map(t=>Math.max(0,(t.heads[0].at-new Date(t.sentHeads).getTime())/864e5));if(lag.length)H.push(`Heads usually reply in ${(lag.reduce((a,b)=>a+b,0)/lag.length).toFixed(1)} days, so follow up after that.`);
 const who={};rep.forEach(x=>who[x.h.who]=(who[x.h.who]||0)+1);const tw=Object.entries(who).sort((a,b)=>b[1]-a[1])[0];if(tw)H.push(`${tw[0]} gives most of the decisions (${tw[1]}).`);
 const cl={};S.tenders.filter(t=>label(t)===1).forEach(t=>t.client&&(cl[t.client]=(cl[t.client]||0)+1));const tc=Object.entries(cl).sort((a,b)=>b[1]-a[1]).slice(0,3);if(tc.length)H.push('Clients you bid most: '+tc.map(x=>x[0]+' ('+x[1]+')').join(', ')+'.');
 const up={};S.tenders.forEach(t=>(t.log||[]).forEach(l=>{const m=l.what.match(/^(Date extension|Corrigendum|Pre-bid response|Meeting notice) noted/);if(m)up[m[1]]=(up[m[1]]||0)+1}));const tu=Object.entries(up).sort((a,b)=>b[1]-a[1])[0];if(tu)H.push(`Most common portal update: ${tu[0]} (${tu[1]} times).`);
 return H}
TITLES.learn='What Bid Desk learned';
V.learn=()=>{const m=train();const s=stats();const top=(d,o)=>Object.entries(d).filter(([w,c])=>c>=3).map(([w,c])=>[w,c/((o[w]||0)+c)]).sort((a,b)=>b[1]-a[1]).slice(0,8).map(x=>`<span class="chip">${esc(x[0])}</span>`).join('');
 return `<div class="aicard"><span class="lbl" style="color:#FFB08F">🧠 SELF-LEARNING</span><div style="font-size:14px;line-height:1.45">Bid Desk learns from every decision you and the heads make: stage moves, "Heads said", Drop and your own verdict changes. Its fit score and verdict for new tenders change to match how you actually decide. It retrains by itself after each decision, on your phone only.</div></div>
 <div class="hud col"><div class="lbl">LEARNED FROM</div><div class="row"><span>Tenders you went ahead with</span><b>${m.np}</b></div><div class="row"><span>Tenders dropped / no-bid</span><b>${m.nn}</b></div><div class="row"><span>App guessed right</span><b>${s.n?Math.round(s.ok/s.n*100)+'% of '+s.n:'learning…'}</b></div>${m.np+m.nn<20?'<span class="mu">Needs about 20 decided tenders to start; load your past work for a head start.</span>':''}</div>
 <div class="hud col"><div class="lbl">WORDS THAT MEAN "WE BID"</div><div class="row" style="flex-wrap:wrap;gap:6px;justify-content:flex-start">${top(m.p,m.n)||'<span class="mu">Not enough data yet</span>'}</div><div class="lbl">WORDS THAT MEAN "WE DROP"</div><div class="row" style="flex-wrap:wrap;gap:6px;justify-content:flex-start">${top(m.n,m.p)||'<span class="mu">Not enough data yet</span>'}</div></div>
 <div class="hud col"><div class="lbl">YOUR HABITS</div>${habits().map(h=>`<div class="mu">• ${esc(h)}</div>`).join('')||'<span class="mu">Learns as you use Daily round and Heads said.</span>'}</div>
 <button class="btn btn2" onclick="S.tenders.forEach(t=>{if(LIVE.includes(t.stage)&&!t.verdictBy){const r=screen(t);t.fit=r.score;t.verdict=r.v}});save('tenders');toast('Live tenders re-scored with what was learned');App.refresh()">RE-SCORE LIVE TENDERS NOW</button>`};
const _mod=V.modules;V.modules=()=>_mod().replace('<div class="sec">AUTOMATION</div><div class="grid2">',`<div class="sec">AUTOMATION</div><div class="grid2"><div class="hud card mod" onclick="App.go('learn')"><span style="font-size:20px">🧠</span><b style="font-size:14px">Learning</b></div>`);
setTimeout(()=>{train();save('settings')},2000);
})();
