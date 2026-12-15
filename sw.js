try {
  importScripts('https://www.gstatic.com/firebasejs/11.10.0/firebase-app-compat.js');
  importScripts('https://www.gstatic.com/firebasejs/11.10.0/firebase-messaging-compat.js');
  firebase.initializeApp({
    apiKey:'AIzaSyBuv2QA2MUUsxdevgVn7Ln6LTNHl8rQhiY',
    authDomain:'mimbar-6c060.firebaseapp.com',
    projectId:'mimbar-6c060',
    storageBucket:'mimbar-6c060.firebasestorage.app',
    messagingSenderId:'651543083972',
    appId:'1:651543083972:web:744d52fdc6458e11274291',
    measurementId:'G-ELLGB21C33'
  });
  const messaging=firebase.messaging();
  messaging.onBackgroundMessage(payload=>{
    const data=payload.data||{};
    return self.registration.showNotification(data.title||'MIMBAR',{
      body:data.body||'A MIMBAR reminder is ready.',
      icon:data.icon||'./icon-192.png?v=130',
      badge:'./icon-192.png?v=130',
      tag:data.tag||'mimbar-push',
      renotify:true,
      silent:false,
      data:{url:data.url||'./'}
    });
  });
} catch(error) {
  console.error('MIMBAR Firebase Messaging is unavailable in this browser:', error);
}

const CACHE='mimbar-pwa-v181-advanced-notification-diagnostics';
const CORE=['./','./index.html','./manifest.json?v=130','./icon-192.png?v=130','./icon-512.png?v=130','./apple-touch-icon.png?v=130','./mimbar-icon.svg?v=130','./mimbar-hero.jpg','./mimbar-hero-learning.png','./push-client.js?v=9','./push-config.json'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(CORE)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('mimbar-pwa-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(u.origin!==location.origin||e.request.method!=='GET')return;if(u.pathname.endsWith('/events.json')||u.pathname.endsWith('/manifest.json')||u.pathname.endsWith('/push-config.json')){e.respondWith(fetch(e.request,{cache:'no-store'}));return;}if(e.request.mode==='navigate'||u.pathname.endsWith('/index.html')){e.respondWith(fetch(e.request,{cache:'no-store'}).then(r=>{const c=r.clone();caches.open(CACHE).then(x=>x.put('./index.html',c));return r;}).catch(()=>caches.match('./index.html')));return;}e.respondWith(caches.match(e.request).then(h=>h||fetch(e.request).then(r=>{const c=r.clone();caches.open(CACHE).then(x=>x.put(e.request,c));return r;})));});


// Firebase Messaging owns push delivery and invokes onBackgroundMessage above.
self.addEventListener('notificationclick',event=>{
  event.notification.close();
  const target=new URL(event.notification.data?.url||"./",self.location.origin).href;
  event.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(clients=>{
    for(const client of clients){if(new URL(client.url).origin===self.location.origin){client.navigate(target);return client.focus();}}
    return self.clients.openWindow(target);
  }));
});
