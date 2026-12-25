/* Bid Desk v14 — OCR for scanned RFPs (Tesseract, runs on the phone, works offline after the first download) */
(function(){
const P=window.OCR_PATHS||{lib:'https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.min.js',worker:'https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/worker.min.js',core:'https://cdn.jsdelivr.net/npm/tesseract.js-core@5',lang:'https://cdn.jsdelivr.net/npm/@tesseract.js-data/eng/4.0.0_best_int'};
const load=src=>new Promise((r,j)=>{if(window.Tesseract)return r();const s=document.createElement('script');s.src=src;s.onload=r;s.onerror=()=>j(new Error('OCR engine could not be downloaded (needs internet the first time)'));document.head.appendChild(s)});
let W=null,cancel=false;
async function worker(){if(W)return W;await load(P.lib);W=await Tesseract.createWorker('eng',1,{workerPath:P.worker,corePath:P.core,langPath:P.lang,cacheMethod:'write'});await W.setParameters({preserve_interword_spaces:'1',tessedit_pageseg_mode:'4'});return W}
window.OCR={cancel(){cancel=true},
 async pdf(blob,name,onp,ctx){cancel=false;const w=await worker();const lib=await Smart.pdfjs();const doc=await lib.getDocument({data:await blob.arrayBuffer()}).promise;const N=Math.min(doc.numPages,S.settings.ocrMax||150);let out='';const t0=Date.now();
  for(let p=1;p<=N;p++){if(cancel)throw new Error('stopped by you');const pg=await doc.getPage(p);const sc=2;const vp=pg.getViewport({scale:sc});const cv=document.createElement('canvas');cv.width=vp.width;cv.height=vp.height;const cx=cv.getContext('2d');cx.fillStyle='#fff';cx.fillRect(0,0,cv.width,cv.height);await pg.render({canvasContext:cx,viewport:vp}).promise;
   const {data}=await w.recognize(cv);const G=[];(data.words||[]).forEach(wd=>{const s=(wd.text||'').trim();if(!s||wd.confidence<25)return;const b=wd.bbox;G.push({x:Math.round(b.x0/sc),y:-Math.round(((wd.baseline&&wd.baseline.y0)||b.y1)/sc),w:Math.round((b.x1-b.x0)/sc),s,o:1})});
   (ctx._geo=ctx._geo||[]).push({file:name,page:p,items:G,ocr:true});const lines=(data.lines||[]).map(l=>l.text.replace(/\s+$/,'')).filter(Boolean);out+=`\n[p.${p}] `+lines.join('\n');
   const el=document.getElementById('srp');const left=Math.round((Date.now()-t0)/p*(N-p)/1000);if(el)el.innerHTML=`📷 OCR reading scanned page ${p} of ${N} · about ${left>90?Math.round(left/60)+' min':left+' s'} left <button class="chip" onclick="OCR.cancel()">Stop</button>`;onp&&onp(p/N,name+' (OCR '+p+'/'+N+')');cv.width=cv.height=0}
  return out.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g,'')}};
/* warm up in background when online so the first scanned RFP is faster */
setTimeout(()=>{if(navigator.onLine&&S.settings.ocr!==false&&!S.settings.ocrReady)worker().then(()=>{S.settings.ocrReady=true;save('settings')}).catch(()=>{})},8000);
/* review screen: say which files were read by OCR */
const _run=Smart.run.bind(Smart);Smart.run=async function(...a){const r=await _run(...a);const o=this._ocred||[];if(o.length){const sb=document.getElementById('sbody');const b=document.createElement('div');b.innerHTML=`<div class="hud col" style="border-color:#FF8A3D"><b style="color:#FFB08F">📷 Scanned pages read by OCR</b>${o.map(x=>`<div class="mu">✓ ${esc(x)}</div>`).join('')}<div class="mu">OCR can misread small text and tables: the BNB marks OCR tables "check against the RFP".</div></div>`;sb&&sb.insertBefore(b,sb.children[2]||null)}return r};
const _sv=Smart.save.bind(Smart);Smart.save=async function(eid){const r=await _sv(eid);const id=(document.getElementById('x_id')?.value||eid||'').trim();const t=T(id)||T(eid);if(t){t.ocred=this._ocred||[];if(t.ocred.length)t.scanned=[];await saveT(t)}return r};
/* settings switch */
const _set=V.settings;V.settings=()=>_set()+`<div class="hud col"><div class="row"><span><b>📷 OCR for scanned RFPs</b><div class="mu">Reads scanned pages on this phone. Needs internet once to download (~12 MB), then works offline. About 4–8 s per page.</div></span>${sw(S.settings.ocr!==false,"v=>{S.settings.ocr=v;save('settings')}")}</div><div class="mu">Status: ${S.settings.ocrReady?'✅ ready (downloaded)':'⏳ will download on first use'}</div></div>`;
})();
