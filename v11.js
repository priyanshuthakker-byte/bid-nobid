/* Bid Desk v11 — reads ZIPs (also zips inside zips) and many files together as ONE tender, keeps lines and pages,
   overwrites old reading when you load again, and warns when a file belongs to a DIFFERENT tender */
(function(){
const loadJS=src=>new Promise((r,j)=>{const s=document.createElement('script');s.src=src;s.onload=r;s.onerror=j;document.head.appendChild(s)});
const zipLib=async()=>{if(window.JSZip)return JSZip;try{await loadJS('jszip.min.js')}catch(e){await loadJS('https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js')}return JSZip};
const kind=async(blob,name)=>{const h=new Uint8Array(await blob.slice(0,4).arrayBuffer());const n=(name||'').toLowerCase();
 if(h[0]===0x25&&h[1]===0x50&&h[2]===0x44&&h[3]===0x46)return'pdf';
 if(h[0]===0x50&&h[1]===0x4B){if(/\.docx$/.test(n))return'docx';if(/\.xlsx$/.test(n))return'xlsx';const z=await (await zipLib()).loadAsync(blob);if(z.file('word/document.xml'))return'docx';if(z.file('xl/workbook.xml'))return'xlsx';return'zip'}
 if(/\.(txt|csv|html?)$/.test(n))return'text';if(/\.(rar|7z)$/.test(n))return'rar';return/\.pdf$/.test(n)?'pdf':/\.docx$/.test(n)?'docx':'other'};
const ORDER=f=>/(^|[^a-z])(rfp|nit|tender[_ -]?doc|bid[_ -]?doc|notice|eoi|rfq)/i.test(f)?0:/corri|addend|amend|pre[-_ ]?bid|clarif|minutes/i.test(f)?1:/annex|format|appendix|boq|form/i.test(f)?3:2;
/* PDF text with real line breaks (needed for scope / PQ word-to-word) */
Smart.pdfText=async function(buf,maxPages=300){const lib=await this.pdfjs();const doc=await lib.getDocument({data:buf}).promise;let out='';
 for(let p=1;p<=Math.min(doc.numPages,maxPages);p++){const pg=await doc.getPage(p);const c=await pg.getTextContent();let line='',lastY=null,s='';
  const G=[];(this._geo=this._geo||[]).push({file:this._curFile||'',page:p,items:G});let VP=null;try{VP=pg.getViewport({scale:1})}catch(e){}const TF=(m)=>{if(!VP||!lib.Util)return[m[4],m[5]];const t=lib.Util.transform(VP.transform,m);return[t[4],-t[5]]};for(const it of c.items){const P=it.transform?TF(it.transform):[0,0];if(it.str&&it.str.trim()&&it.transform)G.push({x:Math.round(P[0]),y:Math.round(P[1]),w:Math.round(it.width||0),s:it.str.replace(/[\u0000-\u001F\uF000-\uF8FF]/g,'')});const y=it.transform?Math.round(it.transform[5]):null;if(lastY!==null&&y!==null&&Math.abs(y-lastY)>3){s+=line.trim()+'\n';line=''}line+=(line&&!/\s$/.test(line)?' ':'')+it.str;if(it.hasEOL){s+=line.trim()+'\n';line='';lastY=null}else lastY=y}
  s+=line.trim();out+=`\n[p.${p}] `+s.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g,'').replace(/\n{3,}/g,'\n\n')}
 return out};
/* read anything: pdf, docx, zip (nested), many files */
Smart.read=async function(blob,name,onp){this._sigs=new Set();this._geo=[];this._ocred=[];const list=[];const files=[];let skipped=[];
 async function walk(b,n,depth){const k=await kind(b,n);if(k==='zip'&&depth<4){const z=await (await zipLib()).loadAsync(b);const E=[];z.forEach((p,f)=>{if(!f.dir&&!/__MACOSX|\/\.|^\./.test(p))E.push(f)});for(const f of E){const nb=await f.async('blob');await walk(nb,f.name.split('/').pop(),depth+1)}}
  else if(k==='pdf'||k==='docx'||k==='text')list.push({b,n,k});else{files.push(n);if(k==='rar')skipped.push(n+' (RAR: unzip it first)')}}
 if(Array.isArray(blob)){for(const x of blob)await walk(x.blob,x.name,0)}else await walk(blob,name,0);
 list.sort((a,b)=>ORDER(a.n)-ORDER(b.n));const per=[];let txt='';
 for(let i=0;i<list.length&&i<40;i++){const{b,n,k}=list[i];onp?.(i/list.length,n);this._curFile=n;let t='';try{t=k==='pdf'?await this.pdfText(await b.arrayBuffer()):k==='docx'?await this.docxText(await b.arrayBuffer()):(await b.text()).replace(/<style[\s\S]*?<\/style>/gi,' ').replace(/<\/(tr|p|div|h\d|li)>/gi,'\n').replace(/<[^>]+>/g,' ').replace(/&nbsp;/g,' ').replace(/&amp;/g,'&');const sig=t.replace(/\s+/g,'').slice(0,3000);if(sig.length>200&&(this._sigs=this._sigs||new Set()).has(sig)){skipped.push(n+' (same as another file)');continue}if(sig.length>200)this._sigs.add(sig)}catch(e){skipped.push(n+' (could not open)')}
  files.push(n);if(k==='pdf'){const np=(t.match(/\[p\.\d+\]/g)||[]).length||1;const ch=t.replace(/\[p\.\d+\]/g,'').replace(/\s/g,'').length;if(ch<150||ch/np<200){if(window.OCR&&S.settings.ocr!==false){try{this._geo=(this._geo||[]).filter(g=>g.file!==n);t=await OCR.pdf(b,n,onp,this);(this._ocred=this._ocred||[]).push(n+` (${np} pages read by OCR)`)}catch(e){skipped.push(n+` (scanned, ${np} pages — OCR failed: ${e.message||e})`)}}else skipped.push(n+` (scanned, ${np} pages, no text)`)}}per.push({n,ids:ids(t),name:(t.match(/(?:name of (?:the )?(?:work|project|assignment)|title of (?:the )?(?:work|project|tender))\s*[:\-]?\s*(.{15,160}?)(?:\.|\n)/i)||[])[1]||''});txt+=`\n\n=== ${n} ===\n`+t}
 this._per=per;this._skipped=skipped;return{txt,files}};
/* tender identity of a document */
function ids(t){const s=new Set();(t.match(/\b20\d{2}_[A-Z][A-Z0-9]{1,12}_\d{3,8}_\d{1,2}\b/g)||[]).forEach(x=>s.add(x));(t.match(/GEM\/20\d{2}\/[BR]\/\d{5,9}/gi)||[]).forEach(x=>s.add(x.toUpperCase()));return[...s]}
function mismatch(existing){const per=(Smart._per||[]).filter(p=>p.ids.length);if(!per.length&&!existing)return null;const count={};per.forEach(p=>p.ids.forEach(i=>count[i]=(count[i]||0)+1));
 const main=existing&&(existing.id.match(/20\d{2}_|GEM\//i)?existing.id.toUpperCase():null)||Object.entries(count).sort((a,b)=>b[1]-a[1])[0]?.[0];if(!main)return null;
 const bad=per.filter(p=>!p.ids.map(x=>x.toUpperCase()).includes(main.toUpperCase()));return bad.length?{main,bad}:null}
/* review screen: add file list + warnings */
const _run=Smart.run.bind(Smart);Smart.run=async function(blob,name,existingId){const r=await _run(blob,name,existingId);const sb=document.getElementById('sbody');if(!sb||!this._x)return r;
 const ex=existingId?T(existingId):null;const mm=mismatch(ex);const sk=this._skipped||[];const per=this._per||[];
 const box=document.createElement('div');box.innerHTML=`${mm?`<div class="hud col" style="border-color:#FF6B6B;background:rgba(255,107,107,.08)"><b style="color:#FF6B6B">⚠ MISMATCH — ${mm.bad.length} file${mm.bad.length>1?'s look':' looks'} like a different tender</b><div class="mu">This tender: <b>${esc(mm.main)}</b></div>${mm.bad.map(b=>`<div class="mu">✗ ${esc(b.n)} → ${esc(b.ids.join(', '))}</div>`).join('')}<div class="mu">If you loaded a wrong file by mistake, tap CANCEL and share the right files. If they are related documents, you can save anyway.</div><button class="btn btn2" onclick="closeSheet()">CANCEL</button></div>`:''}
 ${ex&&ex.rfpText?`<div class="hud col" style="border-color:#FF8A3D"><b>♻ This tender was read before</b><div class="mu">Saving will REPLACE the old reading and remove the old BNB / pre-bid files made from it, so everything is made fresh from these documents.</div></div>`:''}
 <details class="hud"><summary class="mu">📁 ${per.length} document${per.length!==1?'s':''} read${sk.length?' · '+sk.length+' skipped':''} (tap to see)</summary>${per.map(p=>`<div class="mu">✓ ${esc(p.n)}${p.ids.length?' · '+esc(p.ids.join(', ')):''}</div>`).join('')}${sk.map(s=>`<div class="mu" style="color:#FFB08F">✗ ${esc(s)}</div>`).join('')}</details>`;
 sb.insertBefore(box,sb.children[2]||null);return r};
/* save: overwrite old reading + old outputs */
const _save=Smart.save.bind(Smart);Smart.save=async function(eid){const id=(document.getElementById('x_id')?.value||eid||'').trim();const old=T(eid||id);
 if(old&&old.rfpText){const rm=(old.files||[]).filter(f=>/^(BNB|PBQ)_/.test(f.name)||f.name===this._name);for(const f of rm)try{await DB.del('files',f.fid)}catch(e){}old.files=(old.files||[]).filter(f=>!rm.includes(f));delete old.brain;old.pq=[];old.queries=(old.queries||[]).filter(q=>q.sent);touch(old,'Re-read: old reading and old BNB / pre-bid files replaced')}
 const r=await _save(eid);const t=T(id)||T(eid);if(t&&this._per){t.docs=this._per.map(p=>({n:p.n,ids:p.ids}));if(this._x&&this._x.dueOrig)t.dueOrig=this._x.dueOrig;if(this._x&&this._x.corrN)t.corrN=this._x.corrN;await saveT(t)}return r};
/* many files at once */
Smart.runMany=async function(items,existingId){this._many=items;const Z=await zipLib();const z=new Z();items.forEach(i=>z.file(i.name,i.blob));const blob=await z.generateAsync({type:'blob'});return this.run(blob,`Tender documents (${items.length} files).zip`,existingId)};
window.readInboxAll=async()=>{const L=(S.inbox||[]).filter(x=>/\.(pdf|docx?|zip)$/i.test(x.name||'')||/pdf|zip|word/.test(x.type||''));if(!L.length)return toast('No tender documents in Inbox');await Smart.runMany(L.map(x=>({name:x.name,blob:x.blob})));window._fromInbox=L.map(x=>x._k)};
/* clear the used files from Inbox after saving */
const _s2=Smart.save.bind(Smart);Smart.save=async function(eid){const r=await _s2(eid);if(window._fromInbox){for(const k of _fromInbox)try{await DB.del('inbox',k)}catch(e){}window._fromInbox=null;try{await loadInbox()}catch(e){}}return r};
/* tender page: re-read all files of this tender */
window.rereadTender=async id=>{const t=T(id);const items=[];for(const f of(t.files||[]).filter(f=>!/^(BNB|PBQ)_/.test(f.name))){const b=await DB.get('files',f.fid);if(b)items.push({name:f.name,blob:b})}if(!items.length)return toast('No tender documents on this tender yet');await Smart.runMany(items,id)};
const _inb=V.inbox;V.inbox=()=>{const n=(S.inbox||[]).filter(x=>/\.(pdf|docx?|zip)$/i.test(x.name||'')||/pdf|zip|word/.test(x.type||'')).length;return (n>=1?`<button class="btn" style="margin-bottom:8px" onclick="readInboxAll()">⚡ SMART READ ${n>1?'ALL '+n+' FILES AS ONE TENDER':'THIS FILE'} (zip OK)</button>`:'')+_inb()};
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t)return h;const docs=t.docs||[];const b=`<div class="row" style="gap:6px;flex-wrap:wrap;justify-content:flex-start;margin:6px 0"><button class="chip" onclick="rereadTender('${esc(id)}')">♻ Re-read all files (replace old)</button><label class="chip">➕ Add files<input type="file" multiple class="hide" onchange="App.addFiles('${esc(id)}',[...this.files]).then(()=>rereadTender('${esc(id)}'))"></label>${docs.length?`<span class="mu">${docs.length} document(s) read</span>`:''}</div>`;const i=h.indexOf('<div class="hud col" style="border-color:rgba(255,138,61,.5)">');return i>0?h.slice(0,i)+b+h.slice(i):h+b};
})();
/* v11.1 — GeM bid document reader (Bid Details table, Hindi + English labels) + better name/client guards */
(function(){
const _ex=Smart.extract.bind(Smart);
const num=s=>+(String(s||'').replace(/[^\d.]/g,''))||0;
const dt=s=>{const m=String(s||'').match(/(\d{1,2})[-\/.](\d{1,2})[-\/.](\d{4})/);return m?`${m[3]}-${m[2].padStart(2,'0')}-${m[1].padStart(2,'0')}`:''};
const hin=s=>s.replace(/\([^)\n]*[\u0900-\u097F][^)\n]*\)/g,'').replace(/[\u0900-\u097F\u200c\u200d]+/g,'').replace(/ \/ ?(?=\s)/g,' ').replace(/[ \t]{2,}/g,' ');
const after=(txt,re,span=160)=>{const m=txt.match(re);if(!m)return'';return hin(txt.slice(m.index+m[0].length,m.index+m[0].length+span+200)).replace(/^[\s:\-\/|()]+/,'').slice(0,span)};
const cut=s=>s.split(/\n|\s{3,}|(?=(?:Ministry\s*\/|Department Name|Organi[sz]ation Name|Office Name|Item Category|Bid End|Bid Opening|Bid Offer|Contract Period|Estimated Bid|EMD|ePBG|Type of Bid|Total Quantity|Minimum Average|Years of Past|MSE|Startup|Document required|Bid to RA|Primary product|Time allowed|Inspection|Evaluation Method|Arbitration|Mediation|Past Performance|Bid Details|Pre[- ]?Bid)\b)/)[0].replace(/^[\s\/:]+|[\s\/:]+$/g,'').trim();
Smart.extract=function(txt){const x=_ex(txt);
 if(/GEM\/20\d{2}\/[BR]\/\d+/i.test(txt)){const g=txt.match(/GEM\/20\d{2}\/[BR]\/\d+/i)[0].toUpperCase();x.id=g;x.portalName='GeM';x.portal='https://bidplus.gem.gov.in/all-bids';
  const due=dt(after(txt,/Bid End Date\s*\/?\s*Time/i,40));if(due)x.due=due;
  const op=dt(after(txt,/Bid Opening Date\s*\/?\s*Time/i,40));if(op)x.open=op;
  const pb=dt(after(txt,/Pre[- ]?Bid Date\s*(?:and|&)?\s*Time/i,40));if(pb)x.pbm=pb;
  const emd=num(cut(after(txt,/EMD Amount/i,40)));if(emd)x.emd=emd;
  const est=num(cut(after(txt,/Estimated Bid Value/i,40)));if(est)x.value=+(est/1e7).toFixed(4);
  const org=cut(after(txt,/Organi[sz]ation Name/i,120)),off=cut(after(txt,/Office Name/i,120)),dep=cut(after(txt,/Department Name/i,120)),min=cut(after(txt,/Ministry\s*\/\s*State Name/i,120));
  const cl=[off,org,dep].filter(s=>s&&s.length>2&&!/^na$/i.test(s));if(cl.length)x.client=[...new Set(cl)].slice(0,2).join(', ')+(min&&!/^na$/i.test(min)?' ('+min+')':'');
  const item=cut(after(txt,/Item Category/i,260));if(item&&item.length>5)x.name=item.replace(/\s*\(\s*Q\d\s*\)\s*$/,'');
  const per=cut(after(txt,/Contract Period/i,60));if(per)x.period=per;
  const pq=x.pq||[];const to=cut(after(txt,/Minimum Average Annual Turnover of the bidder[^\n]{0,40}?\)/i,60));if(to&&num(to))pq.unshift({c:'Turnover',req:`Minimum Average Annual Turnover of the bidder (For 3 Years): ${to}`,our:'',st:'Fix by query'});
  const ex=cut(after(txt,/Years of Past Experience Required[^\n]{0,40}?service/i,40));if(ex&&num(ex))pq.unshift({c:'Similar work',req:`Years of Past Experience Required for same/similar service: ${ex}`,our:'',st:'Fix by query'});
  const mse=cut(after(txt,/MSE Exemption for Years Of Experience and Turnover/i,20));if(mse)x.mseExempt=/yes/i.test(mse);
  const co=S.settings.company||{};pq.forEach(p=>{if(p.c==='Turnover'&&co.avgTurnover3&&!p.our){const need=Smart.money(p.req)/1e7;if(need){p.our=`Nascent avg turnover (3 FY, CA): ₹ ${co.avgTurnover3} Cr`;p.st=co.avgTurnover3>=need?'Met':'Fix by query'}}
   if(x.mseExempt&&(p.c==='Turnover'||p.c==='Similar work'))p.our=(p.our?p.our+'\n':'')+'GeM: MSE exemption for experience and turnover = Yes (Nascent Udyam registration can be used)'});
  x.pq=pq}
 const LD=window.latestDates?latestDates(txt):{};if(LD.due&&(!x.due||LD.due>x.due)){x.dueOrig=x.due;x.due=LD.due;if(LD.open)x.open=LD.open;x.corrN=LD.n}
 /* guards: a sentence is not a tender name, a generic word is not a client */
 if(x.name&&(/^[a-z]/.test(x.name)||/deadline|shall|thereafter|bidder|hereby|will be|must be/i.test(x.name)||x.name.split(' ').length>40))x.name='';
 if(!x.name){const t=txt.match(/(?:request for proposal|rfp|e-?tender|notice inviting tender|nit)\s*(?:for|:)\s*([A-Z][^\n]{15,180})/i);if(t)x.name=t[1].replace(/\s*\[p\.\d+\].*$/,'').trim()}
 if(x.client&&/^(competent|the|concerned|said|tendering|procuring) authority$/i.test(x.client))x.client='';
 return x};
/* GeM turnover check uses Nascent data like other PQ items */
})();
/* v11.2 — clear Download buttons for BNB / pre-bid files (and a Share fallback for the installed app) */
(function(){
window.dlFile=async(id,fid,name)=>{const b=await DB.get('files',fid);if(!b)return toast('File not on this phone');const f=new File([b],name,{type:b.type||'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});
 try{const a=document.createElement('a');a.href=URL.createObjectURL(f);a.download=name;document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},4000);toast('⬇ Downloading '+name+' to Downloads. If nothing comes, tap "Save / Share".',6000)}catch(e){shareFile(id,fid,name)}};
window.shareFile=async(id,fid,name)=>{const b=await DB.get('files',fid);const f=new File([b],name,{type:b.type||'application/octet-stream'});if(navigator.canShare?.({files:[f]}))navigator.share({files:[f],title:name}).catch(()=>{});else toast('Sharing is not supported here')};
const row=(id,f)=>`<div class="row" style="gap:6px;align-items:center"><span style="flex:1;min-width:0;font-size:13px;word-break:break-all">📄 ${esc(f.name)}</span><button class="chip" onclick="dlFile('${esc(id)}',${f.fid},'${esc(f.name)}')">⬇ Download</button><button class="chip" onclick="shareFile('${esc(id)}',${f.fid},'${esc(f.name)}')">↗ Save / Share</button></div>`;
const _ten=V.tender;V.tender=id=>{const h=_ten(id);const t=T(id);if(!t)return h;const L=(t.files||[]).filter(f=>/^(BNB|PBQ)_/.test(f.name)&&f.fid!=null);if(!L.length)return h;
 const b=`<div class="hud col" style="border-color:rgba(74,222,128,.55)"><div class="lbl" style="color:#4ADE80">⬇ YOUR BNB / PRE-BID FILES (WORD)</div>${L.map(f=>row(id,f)).join('')}<span class="mu">PDF: open the Word file → ⋮ → Save as / Export → PDF.</span></div>`;
 const i=h.indexOf('<div class="hud col" style="border-color:rgba(255,138,61,.5)">');return i>0?h.slice(0,i)+b+h.slice(i):b+h};
})();
