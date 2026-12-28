// The LinguaMiner extension on Disney+: the part that runs inside the page (MAIN
// world). On Netflix it is page.js.
//
// On Disney+ the <video> doesn't know where the film is: it counts from somewhere
// else and changes on every seek (24 Dec 2026: 243 s with the film at 320), and
// writing the time to it does nothing. Its player, <disney-web-player>
// .mediaPlayer, knows it, in milliseconds; seeks and pause also go through it.
// content.js asks for the time with a DOM event and is answered on the spot.
(() => {
  // with two copies installed, each seek would be requested twice (see content.js)
  const root = document.documentElement;
  if (root.hasAttribute("data-linguaminer-page")) return;
  root.setAttribute("data-linguaminer-page", "1");

  // there is another <video> in front, empty or with the last thing it played
  // (content.js picks the same way)
  function theVideo() {
    const all = [...document.querySelectorAll("disney-web-player video")].filter((v) => v.readyState > 0);
    return all.find((v) => v.classList.contains("hive-video")) || all.find((v) => !v.paused) || all[0] || null;
  }
  const player = () => {
    const v = theVideo();
    const el = (v && v.closest("disney-web-player")) || document.querySelector("disney-web-player");
    return (el && el.mediaPlayer) || null;
  };

  // The player's time advances in 250 ms jerks; the <video>'s, smoothly.
  // The difference between the two is fixed from one seek to the next: since the
  // first can only lag behind, the largest of the latest ones is used.
  // The latest ones are counted in video time: they don't expire while paused. If
  // they did, on resuming the time went back one jerk, and auto-pause fired again.
  const WINDOW = 800;              // ms: three jerks
  const JUMP = 400;                // ms: more than one jerk means there was a seek
  let diffs = [];                  // [{at, d}]
  function filmTime(head, video) {
    const now = video.currentTime * 1000;
    const d = head - now;
    if (diffs.length && Math.abs(d - Math.max(...diffs.map((x) => x.d))) > JUMP) diffs = [];
    diffs = diffs.filter((x) => Math.abs(now - x.at) < WINDOW);
    // while paused there are no more jerks: the last thing known is the right one
    if (!video.paused || !diffs.length) diffs.push({ at: now, d });
    return now + Math.max(...diffs.map((x) => x.d));
  }

  document.addEventListener("linguaminer:ask-clock", () => {
    const p = player();
    const info = p && p.timeline && p.timeline.info;
    const video = theVideo();
    if (!info || !video || !Number.isFinite(info.playheadPositionMs)) return;
    document.dispatchEvent(new CustomEvent("linguaminer:clock", { detail: JSON.stringify({
      t: filmTime(info.playheadPositionMs, video) / 1000,
      dur: Number.isFinite(info.programDurationMs) ? info.programDurationMs / 1000 : null,
      spoken: (p.audio && p.audio.selectedLanguage) || "",       // for page-disney-subs.js
    }) }));
  });

  let last = 0;                    // the last seek requested
  let going = null;                // resolves when that seek ends
  let turn = 0;                    // the last play or pause requested
  const order = (name, fn) => document.addEventListener(`linguaminer:${name}`, (e) => {
    const n = name === "seek" ? ++last : 0;
    const failed = () => {         // Disney+ leaves a seek half done if another is requested: that one doesn't count
      if (n && n === last) document.dispatchEvent(new CustomEvent("linguaminer:seek-failed"));
    };
    try {
      const r = fn(player(), e);
      if (!r || !r.catch) return;
      r.catch(failed);
      if (!n) return;
      const over = going = Promise.race([r.catch(() => {}),
        new Promise((ok) => setTimeout(ok, 3000))]);            // in case it never says
      over.then(() => { if (going === over) going = null; });
    } catch (err) {
      failed();
    }
  });
  order("seek", (p, e) => p.seek(Math.max(0, Math.round(Number(e.detail) || 0))));
  // Playing in the middle of a seek could cut it short: it waits for it to end.
  order("play", (p) => {
    const mine = ++turn;
    const go = () => (mine === turn ? p.play() : null);
    return going ? going.then(go) : go();
  });
  order("pause", (p) => { turn++; return p.pause(); });
})();
