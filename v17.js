/* Bid Desk v17 — GeM "download all" (BETA, separate module: switch off in Settings, or delete this one file, nothing else changes)
   1) open GeM bid doc  2) share it here → all hyperlinks found  3) Download all  4) share them back → auto-attach + one zip + Smart read */
(function(){
const on=()=>S.settings.gemDl!==false;
/* collect links from every PDF that is read (annotations + plain URLs in text) */
const _pt=Smart.pdfText.bind(Smart);Smart.pdfText=async function(buf,...a){let copy=null;try{copy=buf.slice(0)}catch(e){}const t=await _pt(buf,...a);
 if(on()&&copy&&/GEM\/20\d{2}\/[BR]\//i.test(t)){try{const lib=await this.pdfjs();const doc=await lib.getDocument({data:copy}).promise;const L=[];for(let p=1;p<=Math.min(doc.numPages,40);p++){const an=await (await doc.getPage(p)).getAnnotations();an.forEach(x=>{if(x.url)L.push(x.url)})}
  (t.match(/https?:\/\/[^\s"')<>]+/g)||[]).forEach(u=>L.push(u));this._links=[...(this._links||[]),...L]}catch(e){}}
 return t};
const _rd=Smart.read.bind(Smart);Smart.read=async function(...a){this._links=[];return _rd(...a)};
const fileOf=u=>decodeURIComponent(u.split('?')[0].split('/').pop()||'');
const DOC=/\.(pdf|xlsx?|docx?|zip|rar|csv)$/i;
function gemLinks(txt,links){const seen=new Set();const out=[];(links||[]).forEach(u=>{u=u.replace(/[.,;]+$/,'');if(!/gem\.gov\.in/i.test(u))return;const f=fileOf(u);if(!DOC.test(f)&&!/documentdownload|downloadMseMiiDoc|biddoc|showbidDocument/i.test(u))return;if(/showCatalogue|termsCondition|websitePolicies|help|sitemap|handbook|circulars|support\//i.test(u))return;if(seen.has(u))return;seen.add(u);
  const m=f&&txt.match(new RegExp('([A-Za-z][^:\\n]{2,90}?)\\s*:\\s*'+f.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')));out.push({url:u,file:f||('gem-doc-'+out.length+'.pdf'),label:m?m[1].replace(/\s+/g,' ').trim().slice(-60):f})});return out}
/* keep the links with the tender */
const _sv=Smart.save.bind(Smart);Smart.save=async function(eid){const id=(document.getElementById('x_id')?.value||eid||'').trim();const L=on()?gemLinks(this._txt||'',this._links):[];const r=await _sv(eid);const t=T(id)||T(eid);
 if(t&&L.length){t.gemLinks=L;t.gemMain=(this._name||'');await saveT(t,`GeM: ${L.length} document link(s) found in the bid document`);setTimeout(()=>{if(App.cur==='tender')App.refresh();toast(`📥 ${L.length} GeM documents found. Open the tender → "Download all".`,6000)},700)}return r};
/* download helpers (never leave the app: hidden frames; fallback = one tap each) */
let q=[],qi=0;window.GemDL={
 all(id){const t=T(id);q=(t.gemLinks||[]).filter(l=>!(t.files||[]).some(f=>f.name===l.file));qi=0;if(!q.length)return toast('All GeM documents are already on this tender ✓');toast(`⬇ Downloading ${q.length} files… if Chrome asks "Allow multiple downloads", tap Allow.`,7000);
  q.forEach((l,i)=>setTimeout(()=>{const f=document.createElement('iframe');f.style.display='none';f.src=l.url;document.body.appendChild(f);setTimeout(()=>f.remove(),60000)},i*1400));
  setTimeout(()=>{App.refresh();sheet(`<b style="font-size:16px">Downloads started</b><div class="mu">Check your Downloads. If some did not come, tap them here one by one:</div>${q.map(l=>`<a class="chip" style="display:block;margin:4px 0;text-decoration:none" href="${esc(l.url)}" target="_blank" rel="noopener">⬇ ${esc(l.label)} <span class="mu">${esc(l.file)}</span></a>`).join('')}<div class="mu" style="margin-top:8px">Then in Downloads select all of them → Share → Bid Desk. The app attaches them to this tender, makes one zip and reads everything.</div><button class="btn btn2" onclick="closeSheet()">OK</button>`)},q.length*1400+800)},
 main(id){const t=T(id);const n=[t.id,t.ref,t.name,t.notes,(t.rfpText||'').slice(0,3000)].join(' ').match(/GEM\/20\d{2}\/[BR]\/\d+/i)?.[0]||t.id;try{navigator.clipboard.writeText(n)}catch(e){}window.open(t.gemUrl||'https://bidplus.gem.gov.in/all-bids','_blank','noopener');toast(t.gemUrl?'Opening the GeM bid document…':`Bid no. ${n} copied. Paste it in GeM search. If GeM shows "no data", the bid is no longer open in search: use the T247 zip instead (it has the GeM bid PDF).`,8000)}};
/* inbox: recognise downloaded GeM files and attach them in one tap */
const base=n=>String(n||'').replace(/\s*\(\d+\)(?=\.[a-z]+$)/i,'').trim();
function matches(){const M={};(S.inbox||[]).forEach(x=>{const b=base(x.name);S.tenders.forEach(t=>{if((t.gemLinks||[]).some(l=>l.file===b)){(M[t.id]=M[t.id]||[]).push(x)}})});return M}
window.gemAttach=async id=>{const t=T(id);const L=matches()[id]||[];if(!L.length)return;busy&&busy('Attaching GeM documents and making the zip…','bat');try{
 const Z=window.JSZip||(await new Promise((r,j)=>{const s=document.createElement('script');s.src='jszip.min.js';s.onload=()=>r(window.JSZip);s.onerror=j;document.head.appendChild(s)}));const z=new Z();
 const main=(t.files||[]).filter(f=>!/^(BNB|PBQ)_|_documents\.zip$/.test(f.name));for(const f of main){const b=await DB.get('files',f.fid);if(b)z.file(f.name,b)}
 for(const x of L){const lb=(t.gemLinks.find(l=>l.file===base(x.name))||{}).label||'';z.file((lb?lb.replace(/[^\w\- ]+/g,'').slice(0,40)+'__':'')+base(x.name),x.blob)}
 const blob=await z.generateAsync({type:'blob'});const nm=`${String(t.id).replace(/[^\w-]+/g,'_')}${t.t247?'_T247-'+t.t247:''}_documents.zip`;
 const old=(t.files||[]).filter(f=>/_documents\.zip$/.test(f.name));for(const f of old)try{await DB.del('files',f.fid)}catch(e){}t.files=(t.files||[]).filter(f=>!old.includes(f));
 await App.addFiles(id,[new File([blob],nm,{type:'application/zip'})]);for(const x of L)try{await DB.del('inbox',x._k)}catch(e){}await loadInbox();
 await saveT(T(id),`GeM: ${L.length} documents attached + zip made (${nm})`);busy.done&&busy.done(`${L.length} files attached · zip ready`);setTimeout(()=>rereadTender(id),900)}catch(e){busy.off&&busy.off();toast('Could not attach: '+e.message,6000)}};
const _inb=V.inbox;V.inbox=()=>{const h=_inb();if(!on())return h;const M=matches();const k=Object.keys(M);if(!k.length)return h;return k.map(id=>`<div class="hud col" style="border-color:rgba(61,220,151,.5)"><b>📎 ${M[id].length} GeM file${M[id].length>1?'s':''} belong to ${esc(id)}</b><div class="mu">${esc((T(id).short||T(id).name||'').slice(0,70))}</div><button class="btn" onclick="gemAttach('${esc(id)}')">ATTACH + ZIP + READ ALL</button></div>`).join('')+h};
/* tender page block */
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t||!on())return h;const isGem=/GEM\/20\d{2}\/[BR]\/\d+|gem\.gov\.in/i.test([t.id,t.ref,t.name,t.notes,t.portal,t.portalName,t.src,(t.rfpText||'').slice(0,3000)].join(' '));if(!isGem&&!(t.gemLinks||[]).length)return h;const L=t.gemLinks||[];const have=L.filter(l=>(t.files||[]).some(f=>f.name.includes(l.file))).length;const zip=(t.files||[]).find(f=>/_documents\.zip$/.test(f.name));
 const b=`<div class="hud col" style="padding:14px"><div class="row" style="justify-content:space-between"><b style="font:700 15px Inter,system-ui">📥 GeM documents <span class="tag info">BETA</span></b>${L.length?`<span class="mu" style="font-size:12px">${L.length} links found</span>`:''}</div>
 ${L.length?`<div class="ft">${L.slice(0,12).map(l=>`<a class="info" style="text-decoration:none;padding:5px 8px;border-radius:999px;font:600 11px Inter" href="${esc(l.url)}" target="_blank" rel="noopener">⬇ ${esc(l.label.slice(0,26))}</a>`).join('')}${L.length>12?`<span>+${L.length-12}</span>`:''}</div>
 <div class="row" style="gap:8px;margin-top:8px"><button class="btn" onclick="GemDL.all('${esc(id)}')">⬇ DOWNLOAD ALL (${L.length})</button></div>${zip?`<div class="mu">✓ Zip on this tender: ${esc(zip.name)}</div>`:'<div class="mu">After downloading: select all in Downloads → Share → Bid Desk → ATTACH + ZIP + READ ALL.</div>'}`
 :`<div class="mu"><b>Easiest:</b> share the <b>T247 zip</b> of this tender to Bid Desk — it already contains the GeM bid document, so all links are found automatically.<br><b>Or</b> open the bid on GeM (only bids still open appear in GeM search), download its PDF and Share it to Bid Desk.</div><button class="btn btn2" onclick="GemDL.main('${esc(id)}')">🌐 OPEN GEM BID DOCUMENT</button>`}</div>`;
 const i=h.indexOf('<div class="hud col" style="padding:14px"><div class="row" style="justify-content:space-between"><b style="font:700 15px Inter,system-ui">Nascent fit');return i>0?h.slice(0,i)+b+h.slice(i):b+h};
/* settings switch */
const _set=V.settings;V.settings=()=>_set()+`<div class="hud col"><div class="row"><span><b>📥 GeM download-all (beta)</b><div class="mu">Finds all document links in a GeM bid PDF, downloads them and zips them. Off = the app works exactly as before.</div></span>${sw(on(),"v=>{S.settings.gemDl=v;save('settings');App.refresh()}")}</div></div>`;
})();
