const C='bd-v3',A=['./','index.html','manifest.json','icon.svg'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(A)));self.skipWaiting()});
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
function db(){return new Promise((r,j)=>{const o=indexedDB.open('bd',1);o.onupgradeneeded=()=>{o.result.createObjectStore('inbox',{autoIncrement:true});o.result.createObjectStore('tenders',{keyPath:'id'})};o.onsuccess=()=>r(o.result);o.onerror=j})}
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);
 if(e.request.method==='POST'&&u.pathname.endsWith('/share')){e.respondWith((async()=>{const home=new URL('./',self.registration.scope);
  try{const f=await e.request.formData(),d=await db(),t=d.transaction('inbox','readwrite');let n=0;
   for(const x of f.getAll('files')){if(x&&x.size!==undefined){t.objectStore('inbox').add({name:x.name||'shared file',size:x.size,type:x.type,blob:x,at:Date.now()});n++}}
   const tx=[f.get('title'),f.get('text'),f.get('url')].filter(Boolean).join(' ');if(tx){t.objectStore('inbox').add({name:'Shared text',text:tx,at:Date.now()});n++}
   await new Promise((r,j)=>{t.oncomplete=r;t.onerror=()=>j(t.error)});home.search='?shared='+n}
  catch(err){home.search='?shareerr='+encodeURIComponent(String(err&&err.message||err))}
  return Response.redirect(home.href,303)})());return}
 if(e.request.method==='GET')e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)))});
