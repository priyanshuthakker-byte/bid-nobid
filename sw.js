const C='bd-v6',A=['./','index.html','app.js','v2.js','v3.js','app.css','manifest.json','icon.svg'];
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
