/* Bid Desk v16 — FIT TAGS: every tender (T247 Excel, shared RFP, typed) is matched with Nascent's past projects and company data
   and shown as short tags: what we have ✓, what we lack ✗, risks ⚠, win chance %, and a verdict tag. */
(function(){
const DOM=[['GIS',/\bgis\b|geo[- ]?spatial|mapping|map\b|arcgis|qgis|spatial/i],['Web portal',/portal|website|web[- ]?(based|application|app)|dashboard/i],['Mobile app',/mobile|android|ios\b|\bapp\b/i],['e-Gov / ERP',/e-?gov|erp|workflow|e-?office|grievance|online (service|system)|management (system|information)|mis\b|software/i],['Property tax',/property tax|property survey|assessment|house tax/i],['Master / Zonal plan',/master plan|zonal (development )?plan|town planning|land use|urban planning/i],['Survey',/survey|dgps|total station|field (data|verification)|enumeration/i],['Drone / LiDAR',/drone|uav|lidar|aerial/i],['Utility / Asset',/utility|asset|water supply|sewer|drainage|electric|pipeline|network mapping/i],['Smart City',/smart city|iccc|command (and|&) control/i],['Land records',/land record|cadastral|revenue map|bhu|khasra/i],['Forest / Env',/forest|wildlife|environment|biodiversity/i],['Data / Analytics',/analytics|data (digitization|digitisation|entry|migration)|ai\b|machine learning/i]];
const lc=s=>String(s||'').toLowerCase();
const projText=p=>lc([p.name,p.client,p.tags,p.notes].join(' '));
function fit(t){const txt=[t.name,t.cat,t.notes,t.client].join(' ')+' '+(t.rfpText||'').slice(0,40000);const tags=[];const co=S.settings.company||{};const P=S.projects||[];
 /* 1. domains asked → do we have projects in them? */
 const asked=DOM.filter(([,r])=>r.test([t.name,t.cat,t.notes].join(' ')||txt.slice(0,6000)));let hasD=0;
 asked.slice(0,4).forEach(([n,r])=>{const have=P.some(p=>r.test(projText(p)));if(have)hasD++;tags.push({k:have?'ok':'bad',t:(have?'✓ ':'✗ ')+n})});
 /* 2. most similar past projects */
 const words=[...new Set(lc(t.name+' '+(t.cat||'')).replace(/[^a-z ]/g,' ').split(/\s+/).filter(w=>w.length>3&&!/^(tender|work|works|services?|supply|selection|agency|consultant|appointment|providing|preparation|development|implementation|design|based|project|year|years|annual|district|state|city|corporation|municipal|authority|department|government|nagar|limited|other|their|with|from|into)$/.test(w)))];
 const sim=P.map(p=>{const h=projText(p);const hit=words.filter(w=>h.includes(w)).length+asked.filter(([,r])=>r.test(h)).length*1.5;return{p,hit}}).filter(x=>x.hit>=2.5).sort((a,b)=>b.hit-a.hit);
 if(sim.length)tags.push({k:'ok',t:`✓ ${sim.length} similar project${sim.length>1?'s':''}`,tip:sim.slice(0,5).map(x=>x.p.name).join('\n')});else tags.push({k:'bad',t:'✗ No similar project'});
 const pastClient=t.client&&P.some(p=>p.client&&lc(p.client).split(/[ ,]+/).filter(w=>w.length>4).some(w=>lc(t.client).includes(w)));if(pastClient)tags.push({k:'ok',t:'★ Past client'});
 /* 3. money */
 const val=t.value?+t.value:(t.emd?+t.emd/0.02/1e7:0);const maxP=Math.max(0,...P.map(p=>+p.value||0));
 if(val){if(co.avgTurnover3&&val>co.avgTurnover3*1.2)tags.push({k:'warn',t:`⚠ ₹${+val.toFixed(1)} Cr > our turnover`});else if(maxP&&val>maxP*1.5)tags.push({k:'warn',t:`⚠ ₹${+val.toFixed(1)} Cr (bigger than past)`});else tags.push({k:'ok',t:`✓ ₹${+val.toFixed(val<1?2:1)} Cr fits`})}
 const toReq=(txt.match(/(average )?annual turnover[^.\n]{0,80}?(?:rs\.?|inr|₹)\s*([\d.,]+)\s*(crore|cr|lakh|lac)/i));if(toReq&&co.avgTurnover3){const n=+toReq[2].replace(/,/g,'')*(/lakh|lac/i.test(toReq[3])?0.01:1);tags.push({k:co.avgTurnover3>=n?'ok':'bad',t:`${co.avgTurnover3>=n?'✓':'✗'} Turnover ₹${n} Cr`})}
 /* 4. certificates */
 const have=lc((S.vault||[]).map(v=>v.name).join(' ')).replace(/\s|\/|iec/g,'');
 [...new Set((txt.match(/ISO\s*\/?\s*(?:IEC\s*)?(9001|27001|20000|14001|45001|42001)|CMMI(?:\s*(?:Level|ML|L)\s*\d)?/gi)||[]).map(x=>x.replace(/\s+/g,' ').toUpperCase().replace('ISO/IEC','ISO').replace(/ISO ?\/? ?/,'ISO ')))].slice(0,3).forEach(c=>{const k=c.replace(/\s|\//g,'').toLowerCase();const ok=!/cmmi/i.test(c)&&have.includes(k);tags.push({k:ok?'ok':'bad',t:(ok?'✓ ':'✗ ')+c})});
 /* 5. manpower */
 const mp=txt.match(/(?:minimum|at least)\s*(\d{2,4})\s*(?:nos\.?\s*)?(?:employees|technical staff|professionals|manpower)/i);if(mp&&co.staff)tags.push({k:co.staff>=+mp[1]?'ok':'bad',t:`${co.staff>=+mp[1]?'✓':'✗'} ${mp[1]} staff`});
 /* 6. never-bid / JV */
 const nb=window.skipWhy&&skipWhy({...t,verdictBy:null,keep:false});if(nb)tags.push({k:'bad',t:'✗ '+nb.split('/')[0].trim()});
 const jvNo=/^no/i.test(t.jvAllowed||'')||/(joint venture|consortium)[^.\n]{0,40}not (be )?(allowed|permitted)/i.test(txt);const needJV=RX.jv.test(txt)&&!asked.some(([n])=>n==='Survey'&&hasD);
 if(jvNo)tags.push({k:'warn',t:'⚠ No JV'});else if(needJV)tags.push({k:'warn',t:'⚠ JV needed'});
 /* 7. time */
 const q=t.qd?days(t.qd):t.pbm?days(t.pbm):null,d=days(t.due);if(d!==null&&d<0)tags.push({k:'bad',t:'✗ Closed'});else if(q!==null&&q>=0)tags.push({k:'info',t:`⏱ Queries ${q}d`});else if(d!==null)tags.push({k:d<=5?'warn':'info',t:`⏱ Closes ${d}d`});
 /* 8. learned from your decisions */
 const L=window.Learn&&Learn.prob(t);if(L)tags.push({k:L.p>=.6?'ok':L.p<.35?'bad':'info',t:`↺ You bid ${Math.round(L.p*100)}% alike`});
 /* win chance + verdict */
 const bad=tags.filter(x=>x.k==='bad').length,ok=tags.filter(x=>x.k==='ok').length;
 let win=30+ok*9-bad*14+(pastClient?10:0)+(sim.length?Math.min(15,sim.length*4):-10)+(L?Math.round((L.p-.5)*20):0)-(needJV?8:0);if(nb||(d!==null&&d<0))win=Math.min(win,5);win=Math.max(2,Math.min(90,win));
 const qOpen=q!==null?q>=0:(d===null||d>=0);let v=nb||(d!==null&&d<0)?'NO-BID':bad===0?(needJV&&!jvNo?'CONDITIONAL · JV':'BID'):qOpen&&!nb?'CONDITIONAL':'NO-BID';
 if(t.brain&&t.brain.verdict&&t.rfpText)v=t.brain.verdict+(v.includes('JV')&&t.brain.verdict!=='NO-BID'?' · JV':'');
 return{tags,win,verdict:v,sim:sim.slice(0,5).map(x=>x.p)}}
window.FIT=fit;
const vk=v=>/^BID/.test(v)?'ok':/CONDITIONAL/.test(v)?'warn':'bad';
const css=document.createElement('style');css.textContent=`.ft{display:flex;flex-wrap:wrap;gap:5px;margin-top:8px}.ft span{font:600 11px/1 Inter,system-ui;padding:5px 8px;border-radius:999px;background:rgba(255,255,255,.06);color:var(--tx);white-space:nowrap}.ft .ok{background:rgba(61,220,151,.14);color:#3DDC97}.ft .bad{background:rgba(255,92,122,.14);color:#FF5C7A}.ft .warn{background:rgba(255,200,87,.14);color:#FFC857}.ft .info{background:rgba(67,224,255,.12);color:#43E0FF}.ft .v{font-weight:800;letter-spacing:.03em}.ft .w{background:linear-gradient(135deg,rgba(67,224,255,.18),rgba(142,124,255,.18));color:#EEF4FF}`;document.head.appendChild(css);
const row=(t,max)=>{const f=fit(t);const T=f.tags.slice(0,max||99);return `<div class="ft"><span class="v ${vk(f.verdict)}">${esc(f.verdict)}</span><span class="w">🎯 ${f.win}% win</span>${T.map(x=>`<span class="${x.k}"${x.tip?` title="${esc(x.tip)}"`:''}>${esc(x.t)}</span>`).join('')}${f.tags.length>T.length?`<span>+${f.tags.length-T.length}</span>`:''}</div>`};
window.fitRow=row;
/* lists: tags on every tender card */
const _tc=window.tcard;if(_tc)window.tcard=function(t){const h=_tc(t);if(t.archived)return h;const i=h.lastIndexOf('</div>');return i>0?h.slice(0,i)+row(t,6)+h.slice(i):h+row(t,6)};
/* tender page: full tag set + similar projects */
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t)return h;const f=fit(t);const b=`<div class="hud col" style="padding:14px"><div class="row" style="justify-content:space-between"><b style="font:700 15px Inter,system-ui">Nascent fit</b><span class="mu" style="font-size:12px">matched with ${S.projects.length} projects · company data</span></div>${row(t)}${f.sim.length?`<div class="ft">${f.sim.map(p=>`<span class="ok" title="${esc(p.client||'')}">📁 ${esc((p.name||'').slice(0,34))}</span>`).join('')}</div>`:''}</div>`;const i=h.indexOf('<div class="row" style="gap:6px;flex-wrap:wrap;justify-content:flex-start;margin:6px 0">');return i>0?h.slice(0,i)+b+h.slice(i):b+h};
/* Smart read review + T247 import: tags right away */
const _run=Smart.run.bind(Smart);Smart.run=async function(...a){const r=await _run(...a);const sb=document.getElementById('sbody');if(sb&&this._x){const x=this._x;const tmp={...x,rfpText:this._txt||'',jvAllowed:x.jvAllowed};const d=document.createElement('div');d.className='hud col';d.style.padding='12px';d.innerHTML=`<b style="font:700 14px Inter,system-ui">Nascent fit (before saving)</b>${row(tmp)}`;sb.insertBefore(d,sb.children[1]||null)}return r};
/* Home: best opportunities by win chance */
const _h=V.home;V.home=()=>{const h=_h();const L=S.tenders.filter(t=>!t.archived&&['Screening','Decided'].includes(t.stage)).map(t=>({t,f:fit(t)})).filter(o=>o.f.verdict!=='NO-BID').sort((a,b)=>b.f.win-a.f.win).slice(0,4);if(!L.length)return h;
 const c=`<div class="hud hcard"><div class="hhead"><b>Best chances to win</b><a onclick="App.go('tenders')">All</a></div>${L.map(({t,f})=>`<div class="h-act" onclick="App.go('tender','${esc(t.id)}')"><span class="ic" style="font:800 12px Inter;color:var(--cy)">${f.win}%</span><span style="min-width:0"><b>${esc((t.short||t.name||t.id).slice(0,60))}</b><div class="ft" style="margin-top:5px"><span class="v ${vk(f.verdict)}">${esc(f.verdict)}</span>${f.tags.slice(0,3).map(x=>`<span class="${x.k}">${esc(x.t)}</span>`).join('')}</div></span></div>`).join('')}</div>`;
 const i=h.indexOf('<div class="hud hcard"><div class="hhead"><b>Pipeline');return i>0?h.slice(0,i)+c+h.slice(i):h+c};
})();
