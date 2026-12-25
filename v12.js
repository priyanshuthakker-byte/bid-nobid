/* Bid Desk v12 — rebuilds the RFP's own PQ / TQ TABLES (columns from the PDF layout), like Claude does; marks NEEDS CLAUDE when a table is too complex */
(function(){
const rowsOf=items=>{const L=[];[...items].sort((a,b)=>b.y-a.y||a.x-b.x).forEach(it=>{const l=L.find(l=>Math.abs(l.y-it.y)<=3);if(l)l.items.push(it);else L.push({y:it.y,items:[it]})});L.forEach(l=>{l.items.sort((a,b)=>a.x-b.x);l.text=l.items.map(i=>i.s).join(' ').replace(/\s+/g,' ').trim()});return L};
const HDR=/(s(r|l)\.?\s*(no|#)|sl\.|s\.\s*no|parameter|criteria|requirement|eligibility|supporting|documents?|marks|score|points|weight|evaluation|description|clause)/i;
const MARK=/^((PQ|EC|QC|TQ|PC|QR)\s*[-.]?\s*\d{1,2}|\d{1,2}[.)]?|[A-H][.)]|[ivx]{1,4}[.)])$/i;
function buildTable(lines,hi){
 let H=[lines[hi]];for(let k=hi+1;k<Math.min(lines.length,hi+6);k++){const l=lines[k];if(lines[k-1].y-l.y>40)break;if(l.text.length>45||l.items.some(i=>i.s.trim().split(/\s+/).length>3))break;if(MARK.test(l.items[0].s.trim()))break;H.push(l)}
 const hx=[];H.flatMap(l=>l.items).sort((a,b)=>a.x-b.x).forEach(it=>{const c=hx.find(c=>it.x<c.x1+10&&it.x+it.w>c.x0-10);if(c){c.x0=Math.min(c.x0,it.x);c.x1=Math.max(c.x1,it.x+it.w);c.t.push(it)}else hx.push({x0:it.x,x1:it.x+it.w,t:[it]})});
 if(hx.length<2||hx.length>8)return null;const cols=hx.map(c=>({x0:c.x0,x1:c.x1,name:c.t.sort((a,b)=>b.y-a.y||a.x-b.x).map(i=>i.s).join(' ').replace(/\s+/g,' ').trim()}));
 const ctr=c=>(c.x0+c.x1)/2;const cut=cols.map((c,i)=>i?(ctr(cols[i-1])+ctr(c))/2:-1e9);let colOf=x=>{let k=0;for(let i=0;i<cut.length;i++)if(x>=cut[i])k=i;return k};
 const body=[];for(let k=hi+H.length;k<lines.length;k++){const l=lines[k],t=l.text;if(!t)continue;if(body.length&&/^(\d+(\.\d+)+)\s+[A-Z]/.test(t)&&l.items[0].x<cols[0].x1+40&&!MARK.test(l.items[0].s.trim()))break;if(body.length&&/^(important terms|note|notes)\b/i.test(t))break;body.push(l)}
 {const its=body.flatMap(l=>l.items);if(its.length>10){const minX=Math.min(...its.map(i=>i.x)),maxX=Math.max(...its.map(i=>i.x+i.w));const B=2,N=Math.ceil((maxX-minX)/B)+2,cov=new Uint16Array(N);its.forEach(i=>{for(let x=Math.floor((i.x-minX)/B);x<=Math.floor((i.x+i.w-minX)/B)&&x<N;x++)cov[x]++});
  const gut=[];let st=-1;for(let x=0;x<N;x++){if(cov[x]===0){if(st<0)st=x}else if(st>=0){if((x-st)*B>=6)gut.push(minX+(st+x)/2*B);st=-1}}
  let last=-1e9;for(let i=1;i<cut.length;i++){let best=null,d=1e9;gut.forEach(g=>{if(g>last&&Math.abs(g-cut[i])<d){d=Math.abs(g-cut[i]);best=g}});if(best!==null&&d<160){cut[i]=best;last=best}}}}
 colOf=x=>{let k=0;for(let i=0;i<cut.length;i++)if(x>=cut[i])k=i;return k};
 const mk=body.filter(l=>l.items[0].x<cut[1]&&MARK.test(l.items[0].s.trim()));if(mk.length<2)return null;const mx=Math.max(...mk.map(l=>l.items[0].x+l.items[0].w));if(cols.length>1&&mx+6<cut[1]){cut[1]=Math.max(cols[0].x1,mx)+6}colOf=x=>{let k=0;for(let i=0;i<cut.length;i++)if(x>=cut[i])k=i;return k};
 /* rows: find row boundaries from the text-heaviest column (cell padding = bigger gap), then cut every column there */
 const chars=cols.map(()=>0);body.forEach(l=>l.items.forEach(it=>chars[colOf(it.x)]+=it.s.length));const mc=chars.indexOf(Math.max(...chars));
 const ys=[...new Set(body.flatMap(l=>l.items.filter(it=>colOf(it.x)===mc).map(it=>it.y)))].sort((a,b)=>b-a);const g2=[];for(let i=1;i<ys.length;i++)g2.push(ys[i-1]-ys[i]);const med=[...g2].sort((a,b)=>a-b)[Math.floor(g2.length/2)]||12;
 const bounds=[];for(let i=1;i<ys.length;i++)if(ys[i-1]-ys[i]>med*1.3)bounds.push((ys[i-1]+ys[i])/2);
 mk.forEach(m=>{/* a marker that sits inside a band of the main column also starts a row at the band top */});
 const bandOf=y=>{let k=0;for(const b of bounds)if(y<b)k++;return k};const nb=bounds.length+1;const bandRows=Array.from({length:nb},()=>cols.map(()=>[]));const bandHasMk=new Array(nb).fill(false);
 body.forEach(l=>l.items.forEach(it=>{const bi=bandOf(it.y);bandRows[bi][colOf(it.x)].push({y:it.y,x:it.x,s:it.s});if(mk.includes(l)&&it===l.items[0])bandHasMk[bi]=true}));
 const rows=[];let cur=null;bandRows.forEach((br,i)=>{if(!br.some(c=>c.length))return;if(bandHasMk[i]||!cur){cur=br;rows.push(cur)}else br.forEach((c,j)=>cur[j].push(...c))});
 if(rows.length<2)return null;
 const R=rows.map(r=>r.map(c=>c.sort((a,b)=>b.y-a.y||a.x-b.x).map(i=>i.s).join(' ').replace(/\s+/g,' ').trim()));
 const numeric=R.filter(r=>r.slice(1).some(c=>/^\d{1,3}(\s|$)/.test(c)||/\b\d{1,3}\s*(marks?)?$/.test(c))).length;
 const empties=R.reduce((n,r)=>n+r.filter(c=>!c).length,0);const hindi=R.join(' ').match(/[\u0900-\u097F]/g);
 const multi=R.some(r=>r.slice(1).some(c=>(c.match(/\b\d{1,3}\b/g)||[]).length>=3&&c.length<40));return{cols:cols.map(c=>c.name),rows:R,numeric,multi,complex:multi||empties>R.length*cols.length*0.3||!!hindi||R.some(r=>r.join(' ').length>1200)}}
function findTables(geo){const out={pq:null,tq:null};
 for(let g=0;g<geo.length;g++){const lines=rowsOf(geo[g].items);const ctx=k=>lines.slice(Math.max(0,k-6),k).map(l=>l.text).join(' ')+' '+(g?rowsOf(geo[g-1].items).slice(-4).map(l=>l.text).join(' '):'');
  for(let k=0;k<lines.length;k++){const l=lines[k];const hits=l.items.filter(i=>HDR.test(i.s)).length;if(hits<2&&!(hits>=1&&/(s(r|l)\.?|sr)\s*$/i.test(l.items[0]?.s||'')))continue;
   const c=ctx(k)+' '+l.text;const kind=/(technical|evaluation|score|marks|marking|weightage)/i.test(c)&&/marks|score|points/i.test(l.text+' '+(lines[k+1]?.text||'')+' '+(lines[k+2]?.text||''))?'tq':/(eligibility|pre-?qualification|qualification criteria)/i.test(c)?'pq':null;if(!kind)continue;
   /* continue on next 2 pages */
   let k0=k;while(k0>0&&lines[k0-1].y-lines[k0].y<30&&lines[k0-1].text.length<=40&&!lines[k0-1].items.some(i=>i.s.trim().split(/\s+/).length>3)&&!/^\d+(\.\d+)+\s|[:\-]$/.test(lines[k0-1].text))k0--;let L=lines.slice(k0);for(let n=1;n<=2&&g+n<geo.length;n++){if(geo[g+n].file!==geo[g].file)break;L=L.concat(rowsOf(geo[g+n].items).filter(x=>!/^\d+\s*(\/|of)\s*\d+$|^page\s+\d+/i.test(x.text)))}
   const tb=buildTable(L,0);const q=tb?(kind==='tq'?tb.numeric*3:0)+tb.rows.length-(tb.complex?5:0)-(/[\u0900-\u097F]/.test(tb.cols.join('')+tb.rows.flat().join(''))?80:0):-1;if(tb&&(!out[kind]||q>out[kind].q))out[kind]={...tb,q,file:geo[g].file,page:geo[g].page}}}
 return out}
window.findTables=findTables;
/* keep the tables with the tender */
const _sv=Smart.save.bind(Smart);Smart.save=async function(eid){const id=(document.getElementById('x_id')?.value||eid||'').trim();const tb=this._geo&&this._geo.length?findTables(this._geo):null;const r=await _sv(eid);const t=T(id)||T(eid);if(t&&tb){t.tables=tb;await saveT(t)}return r};
window.retable=async id=>{/* for tenders read earlier: re-read to get tables */await rereadTender(id)};
})();
window.BD_VER='2026.12.25 · v24';(function(){const _set=V.settings;V.settings=()=>_set()+`<div class="mu" style="text-align:center;margin:10px 0">Bid Desk version ${BD_VER}</div>`;const _su=V.setup;if(_su)V.setup=()=>`<div class="mu" style="text-align:center">App version <b>${BD_VER}</b></div>`+_su()})();
