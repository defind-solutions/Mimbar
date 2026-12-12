const CACHE='mimbar-pwa-v157-notification-visibility';
const CORE=['./','./index.html','./manifest.json?v=130','./icon-192.png?v=130','./icon-512.png?v=130','./apple-touch-icon.png?v=130','./mimbar-icon.svg?v=130','./mimbar-hero.jpg','./mimbar-hero-learning.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(CORE)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('mimbar-pwa-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(u.origin!==location.origin||e.request.method!=='GET')return;if(u.pathname.endsWith('/events.json')||u.pathname.endsWith('/manifest.json')){e.respondWith(fetch(e.request,{cache:'no-store'}));return;}if(e.request.mode==='navigate'||u.pathname.endsWith('/index.html')){e.respondWith(fetch(e.request,{cache:'no-store'}).then(r=>{const c=r.clone();caches.open(CACHE).then(x=>x.put('./index.html',c));return r;}).catch(()=>caches.match('./index.html')));return;}e.respondWith(caches.match(e.request).then(h=>h||fetch(e.request).then(r=>{const c=r.clone();caches.open(CACHE).then(x=>x.put(e.request,c));return r;})));});


self.addEventListener('push',event=>{
  let payload={};
  try{payload=event.data?event.data.json():{};}catch(_){payload={body:event.data?.text?.()||""};}
  const title=payload.title||"MIMBAR";
  const options={
    body:payload.body||"A prayer-time reminder is ready.",
    icon:payload.icon||"./icon-192.png?v=130",
    badge:payload.badge||"./icon-192.png?v=130",
    tag:payload.tag||"mimbar-prayer",
    data:{url:payload.url||"./"}
  };
  event.waitUntil(self.registration.showNotification(title,options));
});
self.addEventListener('notificationclick',event=>{
  event.notification.close();
  const target=new URL(event.notification.data?.url||"./",self.location.origin).href;
  event.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(clients=>{
    for(const client of clients){if(new URL(client.url).origin===self.location.origin){client.navigate(target);return client.focus();}}
    return self.clients.openWindow(target);
  }));
});
