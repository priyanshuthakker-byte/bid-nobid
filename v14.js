/* Bid Desk v14 — OCR for scanned RFPs (Tesseract, runs on the phone, works offline after the first download) */
(function(){
const P=window.OCR_PATHS||{lib:'https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js',worker:'https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/worker.min.js',core:'https://cdn.jsdelivr.net/npm/tesseract.js-core@5',lang:'https://cdn.jsdelivr.net/npm/@tesseract.js-data/eng/4.0.0_best_int'};
const load=src=>new Promise((r,j)=>{if(window.Tesseract)return r();const s=document.createElement('script');s.src=src;s.onload=r;s.onerror=()=>j(new Error('OCR engine could not be downloaded (needs internet the first time)'));document.head.appendChild(s)});
let POOL=null,cancel=false;const NW=Math.max(1,Math.min(3,(navigator.hardwareConcurrency||4)-1));
async function pool(){if(POOL)return POOL;await load(P.lib);POOL=await Promise.all(Array.from({length:NW},async()=>{const w=await Tesseract.createWorker('eng',1,{workerPath:P.worker,corePath:P.core,langPath:P.lang,cacheMethod:'write'});await w.setParameters({preserve_interword_spaces:'1',tessedit_pageseg_mode:'4'});return w}));return POOL}
const worker=async()=>(await pool())[0];
const kv={get:async k=>{try{const db=await DB.open();return await new Promise(r=>{const q=db.transaction('kv').objectStore('kv').get(k);q.onsuccess=()=>r(q.result);q.onerror=()=>r(null)})}catch(e){return null}},put:async(k,v)=>{try{const db=await DB.open();await new Promise(r=>{const tx=db.transaction('kv','readwrite');tx.objectStore('kv').put(v,k);tx.oncomplete=r;tx.onerror=r})}catch(e){}}};
const hashOf=async b=>{const buf=await b.slice(0,262144).arrayBuffer();const h=await crypto.subtle.digest('SHA-1',buf);return b.size+'-'+[...new Uint8Array(h)].slice(0,8).map(x=>x.toString(16).padStart(2,'0')).join('')};
let lock=null;const wake=async on=>{try{if(on&&'wakeLock'in navigator&&!lock){lock=await navigator.wakeLock.request('screen');lock.addEventListener('release',()=>{lock=null})}if(!on&&lock){await lock.release();lock=null}}catch(e){}};
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'&&window.BUSY)wake(true)});
window.OCR={cancel(){cancel=true},
 async pdf(blob,name,onp,ctx){cancel=false;window.BUSY=(window.BUSY||0)+1;await wake(true);try{
  const H=await hashOf(blob);const ws=await pool();const lib=await Smart.pdfjs();const doc=await lib.getDocument({data:await blob.arrayBuffer()}).promise;const N=Math.min(doc.numPages,S.settings.ocrMax||150);
  const res=new Array(N+1);let done=0,cached=0;const t0=Date.now();let next=1;
  const show=()=>{const el=document.getElementById('srp');const fresh=done-cached;const per=fresh?(Date.now()-t0)/fresh:4000/NW;const left=Math.round(per*(N-done)/1000);if(el)el.innerHTML=`📷 OCR page ${done} of ${N}${cached?' ('+cached+' remembered)':''} · ${NW} at a time · about ${left>90?Math.round(left/60)+' min':left+' s'} left<br><span class="mu">Keep the app open: the screen stays on by itself.</span> <button class="chip" onclick="OCR.cancel()">Stop</button>`;onp&&onp(done/N,name+' (OCR '+done+'/'+N+')')};
  async function one(w){while(next<=N){if(cancel)throw new Error('stopped by you');const p=next++;const key='ocr:'+H+':'+p;const c=await kv.get(key);if(c){res[p]=c;done++;cached++;show();continue}
    const pg=await doc.getPage(p);const sc=1.7;const vp=pg.getViewport({scale:sc});const cv=document.createElement('canvas');cv.width=vp.width;cv.height=vp.height;const cx=cv.getContext('2d');cx.fillStyle='#fff';cx.fillRect(0,0,cv.width,cv.height);await pg.render({canvasContext:cx,viewport:vp}).promise;
    const {data}=await w.recognize(cv);cv.width=cv.height=0;const G=[];(data.words||[]).forEach(wd=>{const s=(wd.text||'').trim();if(!s||wd.confidence<25)return;const b=wd.bbox;G.push({x:Math.round(b.x0/sc),y:-Math.round(((wd.baseline&&wd.baseline.y0)||b.y1)/sc),w:Math.round((b.x1-b.x0)/sc),s,o:1})});
    const r={G,text:(data.lines||[]).map(l=>l.text.replace(/\s+$/,'')).filter(Boolean).join('\n')};res[p]=r;kv.put(key,r);done++;show()}}
  show();await Promise.all(ws.map(one));
  let out='';for(let p=1;p<=N;p++){const r=res[p];if(!r)continue;(ctx._geo=ctx._geo||[]).push({file:name,page:p,items:r.G,ocr:true});out+=`\n[p.${p}] `+r.text}
  if(document.visibilityState!=='visible'&&'Notification'in window&&Notification.permission==='granted')try{new Notification('Bid Desk',{body:`OCR finished: ${name} (${N} pages)`})}catch(e){}
  return out.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g,'')}finally{window.BUSY=Math.max(0,(window.BUSY||1)-1);if(!window.BUSY)wake(false)}}};
/* while reading / making files: no pull-to-refresh, no refresh button, no reload by update */
const _dr=window.doRefresh;if(_dr)window.doRefresh=function(...a){if(window.BUSY)return toast('⏳ Busy reading / making files. Refresh is paused until it finishes.',4000);return _dr.apply(this,a)};
window.addEventListener('beforeunload',e=>{if(window.BUSY){e.preventDefault();e.returnValue='Bid Desk is still working. Leave anyway?';return e.returnValue}});
const _rd=Smart.read.bind(Smart);Smart.read=async function(...a){window.BUSY=(window.BUSY||0)+1;try{return await _rd(...a)}finally{window.BUSY=Math.max(0,window.BUSY-1)}};
if(window.BrainMake){const _bm=window.BrainMake;window.BrainMake=async(...a)=>{window.BUSY=(window.BUSY||0)+1;await wake(true);try{return await _bm(...a)}finally{window.BUSY=Math.max(0,window.BUSY-1);if(!window.BUSY)wake(false)}}}
/* warm up in background when online so the first scanned RFP is faster */
setTimeout(()=>{if(navigator.onLine&&S.settings.ocr!==false&&!S.settings.ocrReady)worker().then(()=>{S.settings.ocrReady=true;save('settings')}).catch(()=>{})},8000);
/* review screen: say which files were read by OCR */
const _run=Smart.run.bind(Smart);Smart.run=async function(...a){const r=await _run(...a);const o=this._ocred||[];if(o.length){const sb=document.getElementById('sbody');const b=document.createElement('div');b.innerHTML=`<div class="hud col" style="border-color:#FF8A3D"><b style="color:#FFB08F">📷 Scanned pages read by OCR</b>${o.map(x=>`<div class="mu">✓ ${esc(x)}</div>`).join('')}<div class="mu">OCR can misread small text and tables: the BNB marks OCR tables "check against the RFP".</div></div>`;sb&&sb.insertBefore(b,sb.children[2]||null)}return r};
const _sv=Smart.save.bind(Smart);Smart.save=async function(eid){const r=await _sv(eid);const id=(document.getElementById('x_id')?.value||eid||'').trim();const t=T(id)||T(eid);if(t){t.ocred=this._ocred||[];if(t.ocred.length)t.scanned=[];await saveT(t)}return r};
/* settings switch */
const _set=V.settings;V.settings=()=>_set()+`<div class="hud col"><div class="row"><span><b>📷 OCR for scanned RFPs</b><div class="mu">Reads scanned pages on this phone. Needs internet once to download (~12 MB), then works offline. Reads 2–3 pages at a time, remembers pages already read (a re-read is instant), keeps the screen on while working.</div></span>${sw(S.settings.ocr!==false,"v=>{S.settings.ocr=v;save('settings')}")}</div><div class="mu">Status: ${S.settings.ocrReady?'✅ ready (downloaded)':'⏳ will download on first use'}</div></div>`;
})();
