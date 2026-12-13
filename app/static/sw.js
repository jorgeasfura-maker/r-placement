// Service worker mínimo: permite instalar la app y recibir lo que compartes.
// No guarda mensajes en caché para no dejar copias de tus chats en el teléfono.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});
