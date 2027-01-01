// The LinguaMiner extension on any page that isn't Netflix or Disney+: which video is
// the one being watched.
//
// background.js runs it in every frame of the tab when the icon is clicked, and reads
// what the last line returns. web-site.js goes on using it where the video is. It goes
// by what each <video> does, not by which player it belongs to.
var LMVideo = LMVideo || (() => {
  const WIDE = 200, HIGH = 110;    // smaller: a thumbnail, or a copy for the background
  const AD_SECS = 180;             // no ad is longer
  const AUDIO_SECS = 30;           // shorter: the sound of a button

  const box = (el) => el.getBoundingClientRect();
  const secs = (v) => (Number.isFinite(v.duration) ? v.duration : 0);
  const live = (v) => v.duration === Infinity;
  // the element around, also across the edge of a component
  const up = (el) => el.parentElement || (el.getRootNode && el.getRootNode().host) || null;
  const visible = (el) => !el.checkVisibility || el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const big = (el) => { const r = box(el); return r.width >= WIDE && r.height >= HIGH && visible(el); };
  // nothing to see: a podcast, a radio (a film taken away for a moment does have a picture)
  const sound = (v) => v.localName === "audio" || (!v.videoWidth && !big(v));

  // the inside of a component, which querySelectorAll doesn't enter
  function shadow(el) {
    try { return chrome.dom.openOrClosedShadowRoot(el); } catch (e) { return el.shadowRoot || null; }
  }
  let roots = [], looked = -Infinity;
  function everywhere(what, every) {
    if (Date.now() - looked >= every) {
      looked = Date.now();
      roots = [document];
      for (let i = 0; i < roots.length; i++)
        for (const el of roots[i].querySelectorAll("*")) { const r = shadow(el); if (r) roots.push(r); }
    }
    return roots.flatMap((r) => [...r.querySelectorAll(what)]).filter((el) => el.isConnected);
  }

  // what plays by itself to decorate, and what plays under the pointer in a list
  function preview(v) {
    if (v.loop && v.muted) return true;
    for (let el = v; el; el = up(el)) if (el.localName === "a" && el.href) return true;
    return false;
  }
  const started = (v) => !v.paused || !!(v.played && v.played.length);

  function films(every) {
    const all = everywhere("video, audio", every).filter((v) => !preview(v));
    const seen = all.filter((v) => v.localName === "video" && big(v));
    if (seen.length) return seen;
    return all.filter((v) => (v.localName === "audio" || !v.videoWidth) && (live(v) || secs(v) >= AUDIO_SECS)
      && (started(v) || (v.controls && visible(v))));
  }

  const isAd = (length, film) => length > 0 && length < AD_SECS && length < film / 4;
  // an ad with a <video> of its own goes over the film's
  function above(v, film) {
    const a = box(v), b = box(film), x = b.left + b.width / 2, y = b.top + b.height / 2;
    return v !== film && isAd(secs(v), secs(film)) && x > a.left && x < a.right && y > a.top && y < a.bottom;
  }
  const watched = (list) => list.filter((v) => !list.some((film) => above(v, film)));

  // The one playing or, if none is, the last that played; among several, the longest.
  // `now`: the one in use, which is only left for another that is playing with sound.
  const played = new WeakMap();
  function best(now) {
    const list = films(now && now.isConnected ? 10000 : 2000), at = Date.now();
    for (const v of list) if (!v.paused && !v.ended) played.set(v, at);
    const good = watched(list);
    if (good.includes(now) && (!now.paused || !good.some((v) => v !== now && !v.paused && !v.muted))) return now;
    const last = (v) => played.get(v) || (started(v) ? 1 : 0);
    const area = (v) => box(v).width * box(v).height;
    return good.sort((a, b) => last(b) - last(a) || secs(b) - secs(a) || area(b) - area(a))[0] || null;
  }

  // its place among the films of the page: two on the same address are two films
  const place = (v) => Math.max(0, watched(films(10000)).indexOf(v));

  // there is an ad over the film now
  const covered = (v) => v.paused && films(10000).some((o) => !o.paused && above(o, v));

  // the frames that may hold a player: from another site, Chrome doesn't let us see inside
  function frames(every) {
    return everywhere("iframe", every).filter(big).flatMap((f) => {
      let origin = "";
      try { const u = new URL(f.src, location.href); if (/^https?:$/.test(u.protocol)) origin = u.origin; } catch (e) { /* not an address */ }
      const { width: w, height: h } = box(f);
      const player = f.allowFullscreen || /fullscreen|autoplay|encrypted-media/.test(f.allow || "");
      // without a site of its own: Chrome doesn't let any extension in
      const sealed = f.hasAttribute("sandbox") && !/allow-same-origin/.test(f.getAttribute("sandbox"));
      // Until it loads, what is inside is still the page's own. If its address says this
      // site, or none, and it isn't, it went on to one that nobody names.
      const loading = !!f.contentDocument;
      if (!origin || origin === self.origin) {
        if (loading || !player) return [];
        origin = "";
      }
      return player || (w >= 400 && w > h * 1.2 && w < h * 2.7)
        ? [{ origin, player: !!player, area: Math.round(w * h), sealed, loading }] : [];
    });
  }

  // ---------- where this frame is inside the tab ----------
  // For the picture of a card, which is cut from the whole tab. Each frame asks the one
  // around it; what goes between them is only a position.
  function where() {
    if (window === window.top) return Promise.resolve({ x: 0, y: 0, w: innerWidth, h: innerHeight });
    return new Promise((ok) => {
      const id = String(Math.random());
      const done = (r) => { window.removeEventListener("message", heard); ok(r); };
      const heard = (e) => {
        if (e.source === window.parent && e.data && e.data.lmHere === id) done(e.data.at || null);
      };
      window.addEventListener("message", heard);
      setTimeout(() => done(null), 500);
      window.parent.postMessage({ lmWhere: id }, "*");
    });
  }
  window.addEventListener("message", async (e) => {
    if (!e.data || !e.data.lmWhere || !e.source) return;
    const f = everywhere("iframe", 2000).find((x) => x.contentWindow === e.source);
    if (!f) return;
    const r = box(f), at = await where();
    e.source.postMessage({ lmHere: e.data.lmWhere, at: at && { ...at, x: at.x + r.left + f.clientLeft,
      y: at.y + r.top + f.clientTop } }, "*");
  });

  function look() {
    const v = best(null);
    return {
      on: LMVideo.on ? LMVideo.on() : "",        // LinguaMiner is over a video here: "on" or "off"
      here: !!LMVideo.on,                        // its scripts are in this frame
      origin: self.origin,
      film: v && { secs: secs(v), playing: !v.paused, area: Math.round(box(v).width * box(v).height) },
      frames: frames(2000),
    };
  }

  return { best, place, covered, above, big, where, look, box, secs, live, sound, up, isAd, AD_SECS };
})();
LMVideo.look();
