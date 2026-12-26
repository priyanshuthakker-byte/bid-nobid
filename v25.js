/* Bid Desk v25 — one clear path on every tender: Upload documents → app reads → Make BNB + pre-bid */
(function(){
const pick=(id)=>{const i=document.createElement('input');i.type='file';i.multiple=true;i.accept='.zip,.pdf,.doc,.docx,.xls,.xlsx,.html,.htm,application/zip,application/pdf';i.onchange=()=>Up.go(id,[...i.files]);i.click()};
window.Up={pick,async go(id,files){if(!files.length)return;const t=T(id);if(!t)return;
  if(files.length===1)return Smart.run(files[0],files[0].name,id);
  return Smart.runMany(files.map(f=>({name:f.name,blob:f})),id)}};
/* Smart read button: no files yet → open the file picker straight away (was: "add files first") */
const _ft=Smart.forTender.bind(Smart);Smart.forTender=async function(id){const t=T(id);const has=(t.files||[]).some(f=>/\.(zip|pdf|docx?)$/i.test(f.name)&&!/^(BNB|PBQ)_/.test(f.name));if(!has)return pick(id);return _ft(id)};
/* step card at the top of the tender page */
const css=document.createElement('style');css.textContent=`
.steps{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin:12px 0;box-shadow:var(--sh)}
.steps h4{margin:0 0 4px;font:700 16px var(--ff)}.steps p{margin:0 0 12px;font:400 13px/1.4 var(--ff);color:var(--mu)}
.stp{display:flex;align-items:center;gap:10px;margin:8px 0}.stp i{width:26px;height:26px;border-radius:9px;display:grid;place-items:center;font:700 12.5px var(--ff);font-style:normal;flex:none;background:var(--card2);color:var(--mu)}
.stp.done i{background:var(--okb);color:var(--ok)}.stp.now i{background:var(--ac);color:#fff}.stp span{font:500 14px var(--ff)}.stp.done span{color:var(--mu)}
.steps .btn{margin-top:10px}`;document.head.appendChild(css);
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t)return h;
 const docs=(t.files||[]).filter(f=>!/^(BNB|PBQ)_/.test(f.name));const read=!!t.rfpText;const bnb=(t.files||[]).some(f=>/^BNB_/.test(f.name));const brain=window.Brain&&Brain.get();
 if(read&&bnb)return h;
 const s1=docs.length||read,s2=read,s3=bnb;const now=!s1?1:!s2?2:3;
 const btn=now===1||now===2?`<button class="btn" onclick="Up.pick('${esc(id)}')">📂 Upload tender documents</button><div class="mu" style="font-size:12px;text-align:center;margin-top:6px">Pick the T247 / portal zip, or many PDFs together. ${docs.length?'Files already added: '+docs.length+' · ':''}Old reading is replaced.</div>${now===2&&docs.length?`<button class="btn btn2" style="margin-top:8px" onclick="Smart.forTender('${esc(id)}')">📖 Read the files already added</button>`:''}`
  :brain?`<button class="btn" onclick="BrainMake('${esc(id)}')">🧠 Make BNB + pre-bid queries</button>`:`<button class="btn" onclick="App.go('setup')">🧩 Load the brain file first</button><div class="mu" style="font-size:12px;text-align:center;margin-top:6px">The brain file makes BNB on the phone. Setup shows how.</div>`;
 const card=`<div class="steps"><h4>${now===3?'Documents read: make the BNB':'Make BNB for this tender'}</h4><p>${now===3?'Everything is read. One tap makes the Bid/No-Bid form'+(t.verdict==='NO-BID'?'':' and the pre-bid query letter')+'.':'Three steps. The app does steps 2 and 3 on the phone.'}</p>
 <div class="stp ${s1?'done':now===1?'now':''}"><i>${s1?'✓':1}</i><span>Upload documents (zip / PDFs)</span></div>
 <div class="stp ${s2?'done':now===2?'now':''}"><i>${s2?'✓':2}</i><span>App reads them and fills the details</span></div>
 <div class="stp ${s3?'done':now===3?'now':''}"><i>${s3?'✓':3}</i><span>Make BNB + pre-bid queries</span></div>${btn}</div>`;
 /* put the card right after the tender header card */
 setTimeout(()=>{const c=document.getElementById('stepcard');if(!c)return;const nx=c.nextElementSibling;if(nx)nx.insertAdjacentElement('afterend',c)},0);
 return card.replace('<div class="steps">','<div class="steps" id="stepcard">')+h};
/* tender added by T247 ID: take the real tender no. from the documents */
const _run=Smart.run;Smart.run=async function(blob,name,eid){const r=await _run.apply(this,arguments);try{const t=eid&&T(eid);if(t&&String(t.t247)===String(eid)&&this._txt){const x=this.extract(this._txt);const el=document.getElementById('x_id');const tel=document.getElementById('x_t247');if(tel&&!tel.value)tel.value=eid;if(el&&x.id&&x.id!==eid&&!/^\d{8,10}$/.test(x.id)){el.value=x.id;el.style.borderColor='#3CCB8B'}}}catch(e){}return r};
/* search: a number that's not in the app → add it as a new tender and upload */
const _gs=App.gsearch.bind(App);App.gsearch=function(){const r=_gs();try{const q=(document.getElementById('gq').value||'').trim();const g=document.getElementById('gres');
 if(q.length>=5&&g&&!S.tenders.some(t=>[t.id,t.t247].map(x=>String(x||'').toLowerCase()).includes(q.toLowerCase()))){const d=document.createElement('div');d.className='hud';d.style.cssText='padding:12px 14px!important;cursor:pointer';d.innerHTML=`<b>＋ Add “${esc(q)}” as a new tender</b><div class="mu" style="font-size:12.5px">Then upload its documents and make the BNB</div>`;d.onclick=()=>Up.newFromSearch(q);g.prepend(d)}}catch(e){}return r};
Up.newFromSearch=async q=>{const isT247=/^\d{8,10}$/.test(q);const id=q;let t=T(id);if(!t){t=newT(id);if(isT247)t.t247=q;t.created=Date.now();await saveT(t,'Added from search')}document.getElementById('gsearch')?.classList.add('hide');App.go('tender',id);setTimeout(()=>pick(id),350)};
})();
