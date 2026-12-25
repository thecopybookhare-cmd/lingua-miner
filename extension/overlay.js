// The LinguaMiner extension: the extension page that goes on top of the video.
//
// It loads LinguaMiner (http://127.0.0.1:<port>/?embed=<site>) in an iframe and
// passes messages between the app and content.js. It exists for two reasons:
// Netflix's CSP doesn't allow a 127.0.0.1 iframe in its page, and this way the
// show's site never talks to LinguaMiner directly.
//
// On a page that isn't Netflix or Disney+ (site=web) it does nothing without a pass:
// any page can put this one in a frame, and only content.js, which is there after a
// click on the icon, brings one. Then it asks the app for a ticket for that page.
(() => {
  const port = (/[#&]port=(\d+)/.exec(location.hash) || [])[1] || "8977";
  const SITE = (/[#&]site=(netflix|disney|web)(?:&|$)/.exec(location.hash) || [])[1] || "netflix";
  const PASS = (/[#&]pass=([\w-]+)/.exec(location.hash) || [])[1] || "";
  const LM = `http://127.0.0.1:${port}`;
  // what this extension does on its own; for the rest, asbplayer
  const CAN = ["subs", "record"];
  // the app warns if the extension is old: after updating LinguaMiner you have to
  // reload it in chrome://extensions, or what is new in content.js doesn't arrive
  const EXT = (() => {
    try { return chrome.runtime.getManifest().version || ""; } catch (e) { return ""; }
  })();
  // "normal" if it comes from the store, "development" if loaded from the folder:
  // they update differently, and the app's notice needs to know
  const INSTALL = (async () => {
    try { return (await chrome.management.getSelf()).installType || ""; } catch (e) { return ""; }
  })();

  const frame = document.createElement("iframe");
  frame.allow = "clipboard-write; autoplay";
  // invisible until the app says "I'm alive": if LinguaMiner is closed, Chrome's
  // error page doesn't cover the video
  frame.style.visibility = "hidden";
  function open(more) {
    frame.src = `${LM}/?embed=${SITE}${more}`;
    document.body.appendChild(frame);
  }

  let cs = null;           // MessagePort to content.js
  let alive = false;
  const toCs = [];         // from the app to content.js, before having the port
  const toApp = [];        // from content.js to the app, before it is alive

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
        frame.contentWindow.postMessage({ type: "hello", ext: EXT, install, can: CAN }, LM);
        alive = true;        // now, and not earlier: hello arrives first
        toApp.splice(0).forEach((m) => frame.contentWindow.postMessage(m, LM));
      });
      return;
    }
    sendCs(d);
  });

  let shut = "offline";    // what is wrong if the app never says it is alive
  const timer = setTimeout(() => { if (!alive) sendCs({ type: shut }); }, 8000);

  async function ticket() {
    const own = PASS && await chrome.runtime.sendMessage({ dest: "background", type: "use-pass", pass: PASS }).catch(() => null);
    if (!own || !own.good) { if (PASS) sendCs({ type: "again" }); return; }
    // the page and every frame around, as Chrome tells them
    const r = await fetch(`${LM}/api/streaming/ticket`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ origins: [...location.ancestorOrigins] }) }).catch(() => null);
    if (!r) { clearTimeout(timer); sendCs({ type: "offline" }); return; }
    shut = "blocked";      // the app is open
    if (!r.ok) { clearTimeout(timer); sendCs({ type: "blocked" }); return; }
    open(`&ticket=${(await r.json()).ticket}`);
  }
  if (SITE === "web") {
    ticket();
    // the keyboard, for the app
    window.addEventListener("focus", () => setTimeout(() => frame.contentWindow && frame.contentWindow.focus(), 0));
  } else open("");
})();
