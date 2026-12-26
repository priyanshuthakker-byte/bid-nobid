const C='bd-v38',A=['./','index.html','app.js','v2.js','v3.js','v4.js','v5.js','v6.js','v7.js','v8.js','v9.js','v10.js','v11.js','v12.js','v13.js','v14.js','v15.js','v16.js','v17.js','v18.js','v19.js','exceljs.min.js','docx.iife.js','jszip.min.js','app.css','manifest.json','icon.svg'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(A)).catch(()=>{}));self.skipWaiting()});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
function db(){return new Promise((r,j)=>{const o=indexedDB.open('bd',2);o.onupgradeneeded=()=>{const d=o.result;for(const s of['inbox','files','tenders'])if(!d.objectStoreNames.contains(s))d.createObjectStore(s,s==='tenders'?{keyPath:'id'}:{autoIncrement:true});if(!d.objectStoreNames.contains('kv'))d.createObjectStore('kv')};o.onsuccess=()=>r(o.result);o.onerror=()=>j(o.error)})}
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);
 if(e.request.method==='POST'&&u.pathname.endsWith('/share')){e.respondWith((async()=>{const home=new URL('./',self.registration.scope);
  try{const f=await e.request.formData(),d=await db(),t=d.transaction('inbox','readwrite');let n=0;
   for(const x of f.getAll('files')){if(x&&x.size!==undefined){t.objectStore('inbox').add({name:x.name||'shared file',size:x.size,type:x.type,blob:x,at:Date.now()});n++}}
   const tx=[f.get('title'),f.get('text'),f.get('url')].filter(Boolean).join(' ');if(tx){t.objectStore('inbox').add({name:f.get('title')||'Shared text',text:tx,at:Date.now()});n++}
   await new Promise((r,j)=>{t.oncomplete=r;t.onerror=()=>j(t.error)});home.search='?shared='+n}
  catch(err){home.search='?shareerr='+encodeURIComponent(String(err&&err.message||err))}
  return Response.redirect(home.href,303)})());return}
 if(e.request.method!=='GET'||u.origin!==location.origin)return;
 e.respondWith(fetch(e.request).then(r=>{if(r.ok){const c=r.clone();caches.open(C).then(x=>x.put(e.request,c))}return r}).catch(()=>caches.match(e.request,{ignoreSearch:true}).then(r=>r||caches.match('./'))))});
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(clients.openWindow('./'))});
self.addEventListener('periodicsync',e=>{if(e.tag!=='bd-deadlines')return;e.waitUntil((async()=>{const d=await db();const T=await new Promise(r=>{const q=d.transaction('kv').objectStore('kv').get('tenders');q.onsuccess=()=>r(q.result||[]);q.onerror=()=>r([])});
 const today=new Date();today.setHours(0,0,0,0);const dd=s=>s?Math.round((new Date(s+'T00:00:00')-today)/864e5):null;
 const hot=T.filter(t=>!t.archived&&['Screening','Decided','With heads','Pre-bid','Bid prep'].includes(t.stage)).map(t=>({t,d:Math.min(...[dd(t.qd),dd(t.due)].filter(x=>x!==null&&x>=0),99)})).filter(x=>x.d<=2).sort((a,b)=>a.d-b.d);
 if(hot.length)await self.registration.showNotification('Bid Desk · '+hot.length+' deadline'+(hot.length>1?'s':'')+' in 2 days',{body:hot.slice(0,3).map(x=>`${x.d===0?'TODAY':x.d+'d'} · ${(x.t.name||x.t.id).slice(0,50)}`).join('\n'),icon:'icon.svg',tag:'bd-deadlines'})})())});
