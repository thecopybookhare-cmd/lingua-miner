// Sonda 1 de Prime Video. Se pega UNA vez en la página de una película abierta,
// con los controles a la vista (mover el ratón justo antes).
//
// Solo mira: no hace clic, no salta, no pausa, no escucha eventos, no pide nada
// a la red, no toca cookies ni almacenamiento, no cambia la página y no llama a
// ninguna función ni «getter» del reproductor. Devuelve un JSON con la forma de
// la página: etiquetas, clases, tamaños, capas y relojes. De los textos solo da
// la longitud o un sí/no, salvo las cifras de los relojes y del aviso de anuncio.
(() => {
  const out = { v: "sonda-prime-1" };
  const errores = [];
  const sec = (nombre, fn) => {
    try {
      const r = fn();
      if (r !== undefined) out[nombre] = r;
    } catch (e) {
      let n = "error";
      try { n = String(e.name).slice(0, 30); } catch (e2) { /* ni eso */ }
      errores.push(nombre + ":" + n);
    }
  };
  const seguro = (fn, si_no) => { try { return fn(); } catch (e) { return si_no; } };
  const r1 = (n) => (typeof n === "number" && isFinite(n) ? Math.round(n * 10) / 10 : String(n));
  const r3 = (n) => (typeof n === "number" && isFinite(n) ? Math.round(n * 1000) / 1000 : String(n));

  // ---------- ayudas ----------
  let raices = [], anfitriones = [], total = 0;
  const q = (sel) => raices.flatMap((r) => seguro(() => [...r.querySelectorAll(sel)], []));
  const clases = (el, max = 5) => seguro(() => [...el.classList]
    .filter((c) => /^[\w-]{1,60}$/.test(c))
    .sort((a, b) => /^(atv|dv|web)/i.test(b) - /^(atv|dv|web)/i.test(a)).slice(0, max), []);
  // un id solo sale si parece un nombre, no un identificador de nadie
  const ident = (el) => seguro(() => {
    const i = el.id;
    if (!i || typeof i !== "string") return undefined;
    return /^[a-z][a-z_-]{1,45}\d{0,2}$/i.test(i) ? i : "(" + i.length + ")";
  });
  const caja = (el) => { const b = el.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round); };
  const visible = (el) => seguro(() => {
    const b = el.getBoundingClientRect();
    if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    return b.width > 0 && b.height > 0;
  }, null);
  const ficha = (el, max) => {
    const s = seguro(() => getComputedStyle(el), {});
    return { t: String(el.tagName).toLowerCase(), id: ident(el), c: clases(el, max), caja: seguro(() => caja(el)),
      z: s.zIndex, pos: s.position, ve: visible(el) };
  };
  const corto = (el) => {
    const s = seguro(() => getComputedStyle(el), {});
    return [String(el.tagName).toLowerCase() + (ident(el) ? "#" + ident(el) : ""), ...clases(el, 2)].join(".")
      + " z=" + s.zIndex + " " + s.position;
  };
  const texto = (el) => seguro(() => String(el.textContent || "").replace(/\s+/g, " ").trim(), "");
  const padre = (el) => el.parentElement || seguro(() => el.getRootNode().host, null) || null;
  const dentro = (caja_, el) => { for (let n = el; n; n = padre(n)) if (n === caja_) return true; return false; };
  // «1:02:03», «52:10» o «-52:10» → segundos
  const RELOJ = /[-−]?\d{1,2}(?::\d{2}){1,2}/g;
  const relojes = (t) => (t.match(RELOJ) || []).slice(0, 4);
  const segundos = (c) => c.replace(/[-−]/, "").split(":").reduce((a, x) => a * 60 + Number(x), 0);

  // ---------- la página ----------
  sec("raices", () => {
    raices = [document];
    for (let i = 0; i < raices.length && i < 200; i++) {
      for (const el of raices[i].querySelectorAll("*")) {
        if (++total > 40000) break;
        if (el.shadowRoot) { raices.push(el.shadowRoot); anfitriones.push(el); }
      }
    }
    const propias = {};
    for (const el of q("*")) if (el.tagName.includes("-")) {
      const t = el.tagName.toLowerCase(); propias[t] = (propias[t] || 0) + 1;
    }
    return { elementos: total, sombras: anfitriones.length,
      anfitriones: [...new Set(anfitriones.map((e) => e.tagName.toLowerCase()))].slice(0, 20),
      etiquetas_propias: Object.entries(propias).slice(0, 20) };
  });

  sec("entorno", () => ({
    ventana: [innerWidth, innerHeight], dpr: devicePixelRatio, a_la_vista: document.visibilityState,
    arriba: window === window.top, iframes: q("iframe").length,
    chrome: (/Chrome\/(\d+)/.exec(navigator.userAgent) || [])[1], mac: /Mac/.test(navigator.userAgent),
    hora: Date.now(), reloj_pagina: Math.round(performance.now()) }));

  sec("ruta", () => ({
    web: /(^|\.)primevideo\.com$/.test(location.hostname) ? location.hostname
      : /(^|\.)amazon\./.test(location.hostname) ? "amazon." + location.hostname.split("amazon.")[1] : "otra",
    // solo las palabras conocidas; lo demás, su longitud
    trozos: location.pathname.split("/").filter(Boolean).slice(0, 8).map((x) =>
      /^(detail|region|eu|na|fe|gp|video|watch|play|storefront|-|[a-z]{2}([-_][a-z]{2})?)$/i.test(x) ? x
        : (/^ref=/.test(x) ? "ref=" : "*") + x.length),
    parametros: [...new URLSearchParams(location.search)].length, almohadilla: location.hash.length > 1 }));

  // ---------- los vídeos ----------
  let videos = [], v = null, rep = null;
  const SEL_REP = '[id^="dv-web-player"], .dv-player-fullscreen, .webPlayerSDKContainer';
  sec("videos", () => {
    videos = q("video");
    const area = (x) => seguro(() => { const b = x.getBoundingClientRect(); return b.width * b.height; }, 0);
    const reps = q(SEL_REP);
    const nota = (x) => (x.readyState > 0 ? 4 : 0) + (reps.some((r) => dentro(r, x)) ? 2 : 0) + (area(x) > 0 ? 1 : 0);
    v = [...videos].sort((a, b) => nota(b) - nota(a) || area(b) - area(a))[0] || null;
    return videos.slice(0, 8).map((x) => ({
      ...ficha(x), elegido: x === v || undefined, en_reproductor: reps.some((r) => dentro(r, x)),
      en_sombra: seguro(() => x.getRootNode() !== document), listo: x.readyState, seg: r3(x.currentTime), dur: r3(x.duration),
      pausa: x.paused, fin: x.ended, vel: x.playbackRate, mudo: x.muted, buscando: x.seeking,
      src: !x.currentSrc && !x.src ? "" : /^blob:/.test(x.currentSrc || x.src) ? "blob" : "otro",
      atributo_src: seguro(() => x.hasAttribute("src")), tam: [x.videoWidth, x.videoHeight], llaves: seguro(() => !!x.mediaKeys),
      pistas: seguro(() => [...x.textTracks].map((p) => [p.kind, p.mode, p.cues ? p.cues.length : null]).slice(0, 5)),
      cargado: seguro(() => [...Array(Math.min(x.buffered.length, 4))].map((_, i) => [r1(x.buffered.start(i)), r1(x.buffered.end(i))])),
      saltable: seguro(() => [...Array(Math.min(x.seekable.length, 4))].map((_, i) => [r1(x.seekable.start(i)), r1(x.seekable.end(i))])) }));
  });

  sec("reproductor", () => {
    const todas = {};
    for (const s of ['[id^="dv-web-player"]', ".dv-player-fullscreen", ".webPlayerSDKContainer", ".webPlayerSDKUiWrapper",
      ".webPlayerUIContainer", ".atvwebplayersdk-player-container", ".atvwebplayersdk-overlays-container", ".rendererContainer"]) {
      const els = q(s);
      if (els.length) todas[s] = els.slice(0, 3).map((e) => ({ ...ficha(e, 3), con_el_video: !!v && dentro(e, v), hijos: e.children.length }));
    }
    for (const r of q(SEL_REP)) if (v && dentro(r, v)) { rep = r; break; }
    // de dónde cuelga el vídeo, hasta <body>: es lo que decide quién tapa a quién
    const cadena = [];
    for (let n = v && padre(v); n && cadena.length < 18; n = padre(n)) cadena.push(corto(n) + " " + seguro(() => caja(n).slice(2).join("x"), ""));
    return { raices: todas, cadena };
  });
  const zona = () => rep || (v && v.parentElement) || document.body;

  sec("clases_del_sdk", () => {
    const n = {};
    for (const el of q('[class*="atvwebplayersdk"], [id*="atvwebplayersdk"]')) {
      const nombres = clases(el, 12).filter((c) => /^atvwebplayersdk/.test(c));
      if (/^atvwebplayersdk[a-z-]*$/.test(el.id || "")) nombres.push("#" + el.id);
      for (const c of nombres) { n[c] = n[c] || [0, 0]; n[c][0]++; if (visible(el)) n[c][1]++; }
    }
    return Object.entries(n).slice(0, 90).map(([c, [hay, ve]]) => c.replace("atvwebplayersdk", "~") + " " + hay + "/" + ve);
  });

  // ---------- subtítulos ----------
  const plano = (t) => t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
  sec("subtitulos", () => {
    const r = {};
    for (const s of [".atvwebplayersdk-captions-text", ".atvwebplayersdk-captions-overlay", ".atvwebplayersdk-captions-region",
      '[class*="captions" i]', '[class*="timedtext" i]']) {
      const els = q(s);
      if (els.length) r[s] = els.slice(0, 3).map((e) => ({ ...ficha(e, 3), letras: texto(e).length,
        saltos: e.querySelectorAll("br").length, en_reproductor: dentro(zona(), e) }));
    }
    const uno = q(".atvwebplayersdk-captions-text")[0];
    if (uno) {
      const cadena = [];
      for (let n = padre(uno); n && cadena.length < 12; n = padre(n)) cadena.push(corto(n));
      r.cadena = cadena;
    } else if (v) {
      // sin la clase conocida: textos sueltos en la mitad de abajo del vídeo
      const b = v.getBoundingClientRect();
      r.candidatos = [...zona().querySelectorAll("span, p, div")].filter((e) => {
        const t = texto(e), c = e.getBoundingClientRect();
        return ![...e.children].some((h) => h.tagName !== "BR") && t.length > 1 && t.length < 200
          && c.top > b.top + b.height / 2 && c.bottom <= b.bottom + 2 && c.width > 0;
      }).slice(0, 8).map((e) => ({ ...ficha(e, 4), letras: texto(e).length }));
    }
    const suyo = q(".atvwebplayersdk-captions-text").map(texto).join(" ");
    const asb = q(".asbplayer-subtitles").map(texto).join(" ");
    r.asbplayer = { nodos: q('[class*="asbplayer"]').length, letras: asb.length,
      // ¿dice lo mismo que Prime en este instante? Si no, los relojes no coinciden
      igual: suyo && asb ? plano(suyo) === plano(asb) || plano(asb).includes(plano(suyo)) || plano(suyo).includes(plano(asb)) : null };
    return r;
  });

  // ---------- los otros relojes ----------
  const vistos = [];
  sec("reloj_en_pantalla", () => {
    const hojas = [...zona().querySelectorAll("*")].filter((e) => !e.children.length || /tim(e|ing)/i.test(String(e.className)));
    const ya = new Set();
    for (const e of hojas) {
      const t = texto(e);
      if (t.length > 60) continue;
      const cs = relojes(t), clave = cs.join() + clases(e, 3).join();
      if (!cs.length || ya.has(clave) || vistos.length >= 10) continue;
      ya.add(clave);
      vistos.push({ c: clases(e, 3), relojes: cs, letras: t.length, ve: visible(e), s: cs.map(segundos) });
    }
    return vistos.map(({ s, ...x }) => x);
  });
  sec("barra", () => [...zona().querySelectorAll('[role="slider"], [role="progressbar"], input[type="range"], progress')].slice(0, 5).map((e) => ({
    ...ficha(e, 3), rol: e.getAttribute("role"),
    ahora: Number(e.getAttribute("aria-valuenow") ?? e.value), min: Number(e.getAttribute("aria-valuemin") ?? e.min),
    max: Number(e.getAttribute("aria-valuemax") ?? e.max), texto: relojes(e.getAttribute("aria-valuetext") || "") })));
  sec("cuentas", () => {
    if (!v) return null;
    const dos = vistos.find((x) => x.s.length >= 2), uno = vistos.find((x) => x.s.length === 1);
    const a = dos ? dos.s[0] : uno ? uno.s[0] : null, b = dos ? dos.s[1] : null;
    return { video: r3(v.currentTime), dur: r3(v.duration), pantalla: a, segundo: b,
      // lo que el vídeo va por delante de lo que ve el usuario (cabecera + anuncios)
      adelanto: a === null ? null : r3(v.currentTime - a),
      dur_menos_suma: b === null ? null : r3(v.duration - a - b), dur_menos_segundo: b === null ? null : r3(v.duration - b) };
  });

  // ---------- anuncios ----------
  sec("anuncio", () => {
    const els = q('[class*="ad-timer"], [class*="adtime"], [class*="ad-time"], [class*="ad-badge"], [class*="adbreak" i], [class*="ad-break"], [class*="go-ad-free" i], [class*="atvwebplayersdk-ad"], [data-testid*="ad-" i]');
    return els.slice(0, 8).map((e) => { const t = texto(e);
      return { ...ficha(e, 4), letras: t.length, cifras: t.length < 40 ? (t.match(/\d+/g) || []).slice(0, 4) : [] }; });
  });

  // ---------- qué se está viendo ----------
  sec("titulo", () => {
    const t = document.title || "", cab = texto(q(".atvwebplayersdk-title-text")[0] || { textContent: "" });
    const partes = t.split(/(\s[-–|]\s|\s*[:：]\s)/);
    return { letras: t.length, empieza_por_prime: /^\s*Prime Video\s*[:：]/i.test(t), acaba_en_prime: /Prime Video\s*$/i.test(t),
      dice_prime: /prime video/i.test(t), dice_amazon: /amazon/i.test(t),
      partes: partes.map((x, i) => (i % 2 ? x.trim() : x.length)).slice(0, 12),
      lleva_el_de_la_cabecera: cab ? t.toLowerCase().includes(cab.toLowerCase()) : null };
  });
  sec("cabecera", () => {
    const r = {};
    for (const s of ["title-text", "subtitle-text", "episode-info", "content-title", "episode-timing-container"]) {
      const els = q(".atvwebplayersdk-" + s);
      if (els.length) r[s] = els.slice(0, 2).map((e) => ({ t: e.tagName.toLowerCase(), ve: visible(e), letras: texto(e).length,
        dos_numeros: /\D{0,12}\d{1,3}\D{1,12}\d{1,4}/.test(texto(e)), en_reproductor: dentro(zona(), e) }));
    }
    const m = seguro(() => navigator.mediaSession.metadata, null);
    r.sesion_multimedia = { estado: seguro(() => navigator.mediaSession.playbackState), hay: !!m,
      titulo: m ? String(m.title || "").length : 0, artista: m ? String(m.artist || "").length : 0 };
    return r;
  });

  // ---------- mandos, pantalla completa y capas ----------
  sec("botones", () => {
    const COMPLETA = /full ?screen|pantalla completa|pantalla complet|vollbild|plein écran|schermo intero|tela cheia|ecrã inteiro|全画面|フルスクリーン/i;
    return [...zona().querySelectorAll('button, [role="button"]')].slice(0, 30).map((e) => {
      const et = e.getAttribute("aria-label") || "";
      return { id: ident(e), c: clases(e, 6).filter((c) => /^(atv|dv|web)/i.test(c)), ve: visible(e), caja: seguro(() => caja(e)),
        etiqueta: et.length, completa: COMPLETA.test(et + " " + texto(e)) || /fullscreen/i.test(String(e.className)) || undefined };
    });
  });
  sec("completa", () => {
    const f = document.fullscreenElement;
    return { se_puede: document.fullscreenEnabled, activa: !!f, elemento: f ? ficha(f) : null,
      con_el_video: f && v ? dentro(f, v) : null, con_los_subtitulos: f ? q(".atvwebplayersdk-captions-text").some((e) => dentro(f, e)) : null,
      ventana_entera: seguro(() => innerWidth === screen.width && innerHeight === screen.height),
      body_overflow: getComputedStyle(document.body).overflow, html_overflow: getComputedStyle(document.documentElement).overflow };
  });
  sec("capas", () => {
    if (!v) return null;
    const b = v.getBoundingClientRect(), x = b.left + b.width / 2;
    const en = (y) => document.elementsFromPoint(x, y).slice(0, 7).map(corto);
    return { arriba: en(b.top + b.height * 0.06), centro: en(b.top + b.height / 2), abajo: en(b.top + b.height * 0.85),
      // lo que está en la «capa superior» del navegador tapa cualquier z-index
      capa_superior: seguro(() => q("dialog[open], :popover-open").slice(0, 4).map(corto), []),
      cubre_la_ventana: b.width >= innerWidth - 2 && b.height >= innerHeight - 2 };
  });

  // ---------- ¿sabe la hora algún objeto del reproductor? ----------
  // Solo nombres de propiedades y números que se parecen a la hora del vídeo.
  // Lee valores ya guardados; no ejecuta nada (ni funciones ni getters).
  sec("interno", () => {
    const t0 = performance.now(), LIMITE_MS = 300, LIMITE = 20000;
    const limpio = (k) => { k = String(k).replace(/^(__react[A-Za-z]*)\$.*$/, "$1");
      return /^[A-Za-z_$][A-Za-z_$]{0,38}\d{0,2}$/.test(k) ? k : "?"; };
    const HORA = /time|pos(ition)?|playhead|offset|current|progress|duration|elapsed/i;
    const METODO = /^(get|is)?_?(current|content|media|playback|title)?_?(time|position|playhead|timeline|duration)(s|ms|inms|inseconds)?$|^(seek|seekto|play|pause|getplayer|isadplaying|getadbreaks?)$/i;
    const globales = Object.getOwnPropertyNames(window).filter((k) => /atv|webplayer|dvplayer|primevideo|playersdk|playback/i.test(k)
      && !/^(VideoPlaybackQuality|AnimationPlaybackEvent|AudioPlaybackStats|RemotePlayback)$/.test(k)).slice(0, 25);
    const cola = [];
    const mete = (nombre, o) => { if (o && typeof o === "object") cola.push([nombre, o, 0]); };
    const propios = {};
    for (const [n, el] of [["video", v], ["reproductor", rep], ["sdk", q(".webPlayerSDKContainer")[0]], ["ui", q(".atvwebplayersdk-player-container")[0]]]) {
      if (!el) continue;
      const ks = Object.getOwnPropertyNames(el);
      propios[n] = ks.map(limpio).slice(0, 12);
      for (const k of ks) { const d = Object.getOwnPropertyDescriptor(el, k); if (d && "value" in d) mete(n + "." + limpio(k), d.value); }
    }
    for (const k of globales) { const d = Object.getOwnPropertyDescriptor(window, k); if (d && "value" in d) mete(limpio(k), d.value); }
    const ya = new WeakSet(), numeros = [], metodos = [], t = v ? v.currentTime : NaN;
    let n = 0;
    for (let i = 0; i < cola.length && n < LIMITE; i++) {
      const [ruta, o, hondo] = cola[i];
      cola[i] = null;
      if ((n & 63) === 0 && performance.now() - t0 > LIMITE_MS) break;
      try {
        if (ya.has(o) || o === window || o === document || o instanceof Node || ArrayBuffer.isView(o)) continue;
        ya.add(o); n++;
        if (Array.isArray(o) && o.length > 200) continue;
        for (const k of Object.getOwnPropertyNames(o).slice(0, 300)) {
          const d = Object.getOwnPropertyDescriptor(o, k);
          if (!d || !("value" in d)) continue;
          const x = d.value, p = ruta + "." + limpio(k);
          if (typeof x === "number" && HORA.test(k) && isFinite(x) && x > 0 && numeros.length < 25) {
            const s = Math.abs(x - t) < 1200 ? x : Math.abs(x / 1000 - t) < 1200 ? x / 1000 : null;
            if (s !== null) numeros.push([p.slice(-110), s === x ? "s" : "ms", r3(s - t)]);
          } else if (typeof x === "function") {
            if (METODO.test(k) && metodos.length < 40) metodos.push(p.slice(-110) + "()");
          } else if (x && typeof x === "object" && hondo < 16) cola.push([p, x, hondo + 1]);
        }
        const pr = Object.getPrototypeOf(o);
        if (pr && pr !== Object.prototype && pr !== Array.prototype)
          for (const k of Object.getOwnPropertyNames(pr).slice(0, 200))
            if (METODO.test(k) && metodos.length < 40) metodos.push((ruta + "." + limpio(k)).slice(-110) + "()");
      } catch (e) { /* un objeto que no se deja mirar */ }
    }
    return { globales: globales.map(limpio), propios, mirados: n, ms: Math.round(performance.now() - t0),
      numeros, metodos: [...new Set(metodos)] };
  });

  sec("nuestra_capa", () => ({ linguaminer: document.documentElement.hasAttribute("data-linguaminer"),
    ocultar_subs: !!document.getElementById("linguaminer-hide-subs") }));

  if (errores.length) out.errores = errores;
  try {
    let s = JSON.stringify(out);
    // que quepa: se quita primero lo menos útil
    for (const k of ["botones", "clases_del_sdk", "interno", "capas"]) {
      if (s.length <= 24000) break;
      out[k] = "(quitado: no cabía)";
      s = JSON.stringify(out);
    }
    return s;
  } catch (e) { return '{"v":"sonda-prime-1","errores":["json"]}'; }
})()
