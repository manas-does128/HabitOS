// Keep navigation network-first. Never cache credentials, private documents or uploads.
self.addEventListener('install',e=>e.waitUntil(self.skipWaiting()));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',event=>{
  if(event.request.mode==='navigate')event.respondWith(fetch(event.request).catch(()=>new Response('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>HabitOS</title><h1>HabitOS</h1><p>Reconnect to open your planner.</p><a href="/">Try again</a>',{headers:{'Content-Type':'text/html; charset=utf-8'}})));
});
