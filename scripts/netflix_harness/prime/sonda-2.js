// Prime Video probe 2: the clocks. Paste it 10 s after the first one, with the
// film running and the controls in view (move the mouse just before). It watches
// for 3 seconds and ends by itself. Same rules as the first: read only.
//
// It also serves to compare two moments: before and after a manual seek, an ad,
// or moving to another episode (do src, duration or path change?).
// If the console returns "Promise", repeat it with "await " in front.
(async () => {
  const out = { v: "sonda-prime-2" };
  try {
    const TITULOS = ".atvwebplayersdk-title-text, .atvwebplayersdk-episode-info, .atvwebplayersdk-subtitle-text";
    const r3 = (n) => (typeof n === "number" && isFinite(n) ? Math.round(n * 1000) / 1000 : String(n));
    const seguro = (fn, si_no) => { try { return fn(); } catch (e) { return si_no; } };
    const area = (x) => seguro(() => { const b = x.getBoundingClientRect(); return b.width * b.height; }, 0);
    // a three-digit number: tells whether something is the same as in another run,
    // not what it is
    const huella = (t) => { let h = 7; for (const c of String(t)) h = (h * 31 + c.charCodeAt(0)) % 65521; return h % 1000; };
    const SEL = '[id^="dv-web-player"], .dv-player-fullscreen, .webPlayerSDKContainer';
    const elige = () => {
      const nota = (x) => (x.readyState > 0 ? 4 : 0) + (x.closest(SEL) ? 2 : 0) + (area(x) > 0 ? 1 : 0);
      return [...document.querySelectorAll("video")].sort((a, b) => nota(b) - nota(a) || area(b) - area(a))[0] || null;
    };
    const segundos = (c) => c.replace(/[-−]/, "").split(":").reduce((a, x) => a * 60 + Number(x), 0);
    const plano = (t) => t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
    const dice = (sel) => plano([...document.querySelectorAll(sel)].map((e) => e.textContent || "").join(" "));
    const v = elige();
    if (!v) { out.nada = "sin <video>"; return JSON.stringify(out); }
    const rep = v.closest(SEL) || document.body;
    // the smallest element that carries the clocks
    const reloj = () => {
      let mejor = null;
      for (const e of rep.querySelectorAll('[class*="tim" i], span, div')) {
        const t = String(e.textContent || "");
        if (t.length > 40) continue;
        const cs = t.match(/[-−]?\d{1,2}(?::\d{2}){1,2}/g);
        if (cs && (!mejor || cs.length > mejor.length)) mejor = cs;
        if (mejor && mejor.length === 2) break;
      }
      return mejor;
    };
    out.hora = Date.now();
    out.antes = { t: r3(v.currentTime), dur: r3(v.duration), listo: v.readyState, pausa: v.paused, vel: v.playbackRate,
      src: huella(v.currentSrc || v.src), ruta: huella(location.pathname), pestana: document.title.length,
      videos: document.querySelectorAll("video").length, cabecera: seguro(() => document.querySelectorAll(TITULOS).length, 0) };
    const p0 = performance.now(), t0 = v.currentTime;
    const primero = reloj(), saltos = [];
    let ultimo = primero ? primero.join() : "", subs = dice(".atvwebplayersdk-captions-text");
    let cambios = 0, juntos = 0, iguales = 0, muestras = 0;
    while (performance.now() - p0 < 3000) {
      await new Promise((ok) => setTimeout(ok, 50));
      muestras++;
      const cs = reloj(), clave = cs ? cs.join() : "";
      // right when the on-screen clock changes second, the exact lead is known
      if (cs && clave !== ultimo && ultimo) saltos.push(r3(v.currentTime - segundos(cs[0])));
      ultimo = clave;
      const s = dice(".atvwebplayersdk-captions-text"), a = dice(".asbplayer-subtitles");
      if (s !== subs) { cambios++; subs = s; }
      if (s && a) { juntos++; if (s === a || a.includes(s) || s.includes(a)) iguales++; }
    }
    const pasado = (performance.now() - p0) / 1000;
    out.reloj = { al_empezar: primero, al_acabar: ultimo ? ultimo.split(",") : null, adelanto_exacto: saltos };
    out.marcha = { segundos: r3(pasado), avanza: r3(v.currentTime - t0), muestras };
    out.subtitulos = { cambios, letras: subs.length, a_la_vez_que_asbplayer: juntos, iguales };
    out.despues = { t: r3(v.currentTime), dur: r3(v.duration), src: huella(v.currentSrc || v.src), sigue_puesto: v.isConnected, mismo: elige() === v };
  } catch (e) { out.error = seguroNombre(e); }
  return JSON.stringify(out);
  function seguroNombre(e) { try { return String(e.name).slice(0, 30); } catch (e2) { return "error"; } }
})()
