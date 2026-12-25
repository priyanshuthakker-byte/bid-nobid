const C='bd-v2',A=['./','index.html','manifest.json','icon.svg'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(A)));self.skipWaiting()});
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
function db(){return new Promise((r,j)=>{const o=indexedDB.open('bd',1);o.onupgradeneeded=()=>{o.result.createObjectStore('inbox',{autoIncrement:true});o.result.createObjectStore('tenders',{keyPath:'id'})};o.onsuccess=()=>r(o.result);o.onerror=j})}
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);
 if(e.request.method==='POST'&&u.pathname.endsWith('/share')){e.respondWith((async()=>{const f=await e.request.formData(),d=await db(),t=d.transaction('inbox','readwrite');
  for(const x of f.getAll('files'))t.objectStore('inbox').add({name:x.name,size:x.size,type:x.type,blob:x,at:Date.now()});
  const tx=[f.get('title'),f.get('text'),f.get('url')].filter(Boolean).join(' ');if(tx)t.objectStore('inbox').add({name:'Shared text',text:tx,at:Date.now()});
  await new Promise(r=>t.oncomplete=r);return Response.redirect('./?shared=1',303)})());return}
 if(e.request.method==='GET')e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)))});
