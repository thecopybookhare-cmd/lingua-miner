// La extensión de LinguaMiner: la página de la extensión que va encima del vídeo.
//
// Carga LinguaMiner (http://127.0.0.1:<puerto>/?embed=<web>) en un iframe y
// pasa los mensajes entre la app y content.js. Existe por dos razones: la CSP
// de Netflix no deja meter en su página un iframe de 127.0.0.1, y así la web
// de la serie nunca habla con LinguaMiner directamente.
(() => {
  const port = (/[#&]port=(\d+)/.exec(location.hash) || [])[1] || "8977";
  const SITE = (/[#&]site=(netflix|disney)(?:&|$)/.exec(location.hash) || [])[1] || "netflix";
  const LM = `http://127.0.0.1:${port}`;
  // la app avisa si la extensión es vieja: tras actualizar LinguaMiner hay que
  // recargarla en chrome://extensions, o no llega lo nuevo de content.js
  const EXT = (() => {
    try { return chrome.runtime.getManifest().version || ""; } catch (e) { return ""; }
  })();
  // «normal» si viene de la tienda, «development» si se cargó de la carpeta:
  // se actualizan de forma distinta, y el aviso de la app lo tiene que saber
  const INSTALL = (async () => {
    try { return (await chrome.management.getSelf()).installType || ""; } catch (e) { return ""; }
  })();

  const frame = document.createElement("iframe");
  frame.allow = "clipboard-write; autoplay";
  // invisible hasta que la app diga «estoy viva»: si LinguaMiner está cerrado,
  // la página de error de Chrome no tapa el vídeo
  frame.style.visibility = "hidden";
  frame.src = `${LM}/?embed=${SITE}`;
  document.body.appendChild(frame);

  let cs = null;           // MessagePort hacia content.js
  let alive = false;
  const toCs = [];         // de la app a content.js, antes de tener el puerto
  const toApp = [];        // de content.js a la app, antes de que esté viva

  function sendCs(m) { if (cs) cs.postMessage(m); else toCs.push(m); }
  function sendApp(m) {
    if (alive) frame.contentWindow.postMessage(m, LM);
    else { toApp.push(m); if (toApp.length > 50) toApp.shift(); }
  }

  window.addEventListener("message", (e) => {
    const d = e.data;
    if (e.source === window.parent && d && d.type === "lm-hello" && e.ports[0] && !cs) {
      cs = e.ports[0];
      cs.onmessage = (ev) => sendApp(ev.data);
      toCs.splice(0).forEach((m) => cs.postMessage(m));
      return;
    }
    if (e.source !== frame.contentWindow || e.origin !== LM || !d || typeof d !== "object") return;
    if (d.type === "alive") {
      clearTimeout(timer);
      frame.style.visibility = "visible";
      INSTALL.then((install) => {
        frame.contentWindow.postMessage({ type: "hello", ext: EXT, install }, LM);
        alive = true;        // ahora, y no antes: hello llega el primero
        toApp.splice(0).forEach((m) => frame.contentWindow.postMessage(m, LM));
      });
      return;
    }
    sendCs(d);
  });

  const timer = setTimeout(() => { if (!alive) sendCs({ type: "offline" }); }, 8000);
})();
