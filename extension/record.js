// The LinguaMiner extension: the recording of one line, seen from the show's page.
// content.js uses it (same isolated world). It takes the video to the start of the
// line, records the tab while it plays, and leaves things as they were. It also hears a
// bit of what is playing (hear), to put the subtitles on time.
//
// io is what content.js lends: clock() → {t} or null, ready(), paused(), play(),
// pause(), seek(t), rate(r) → the previous one, crop() (null: only sound), alone(on) →
// only the video shows, ask(state), quiet() → it has no sound, and left(seconds).
var LMRecord = (() => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // async: if the extension was reloaded with the film open, sendMessage throws at once
  const tell = async (type, more) => {
    try {
      return (await chrome.runtime.sendMessage({ ...more, dest: "background", type })) || { error: "no-answer" };
    } catch (e) { return { error: String((e && e.message) || e) }; }
  };

  const WAIT_MS = 25000;           // for each click on the icon
  const WAIT_AGAIN_MS = 8000;      // whoever knows it and let the last notice go by: don't insist as much
  const SEEK_MS = 10000;           // Disney+ may load again
  const LEAD = 0.2, TAIL = 0.3;    // seconds of air around the line
  const BIT = 15;                  // seconds: with less, there is little to compare
  const MOST = 43;                 // recorder.js stops by itself at 45
  let busy = false;
  let hearing = null;              // {done, enough}: a card can cut it short
  let allowed = null;              // who is waiting for the click
  let ignored = false;

  chrome.runtime.onMessage.addListener((m) => {
    if (m && m.type === "record-allowed" && allowed) allowed(m);
  });

  // waits for the click on the icon; "" if it can record now, or why it can't
  async function refused(io, wait) {
    const now = await tell("can", { wait });
    if (now.ready) return "";
    if (now.taken) return "taken";                   // by another extension: a click won't help
    if (!wait || /invalidated/.test(now.error)) return "not-allowed";
    io.pause();                      // so that the line doesn't go by meanwhile
    io.ask("click");
    let limit = Date.now() + (ignored && now.known ? WAIT_AGAIN_MS : WAIT_MS);
    let answered = false;
    ignored = true;
    try {
      while (Date.now() < limit) {
        const m = await Promise.race([new Promise((ok) => { allowed = ok; }),
                                      sleep(limit - Date.now())]);
        if (!m) return "not-allowed";                // time ran out
        limit = Date.now() + WAIT_MS;
        if (m.asking) continue;                      // Chrome's question is on screen
        if (!m.again) {                              // not ready: the answer was no
          answered = true;
          ignored = !m.ready && !m.taken;
          return m.ready ? "" : m.taken ? "taken" : "not-allowed";
        }
        io.ask("again");
      }
      return "not-allowed";
    } finally {
      allowed = null;
      io.ask("");
      tell("stop-waiting", { late: !answered });
    }
  }

  async function arrive(io, t) {
    const limit = Date.now() + SEEK_MS;
    io.seek(t);
    while (Date.now() < limit) {
      await sleep(60);
      const now = io.clock();
      if (now && Math.abs(now.t - t) < 0.5 && io.ready()) return true;
    }
    return false;
  }

  // → {audio, image, from, until} (base64; from and until, the line inside the
  // audio, in seconds) or {error}
  async function line(io, start, end, wait) {
    if (hearing) { hearing.enough = true; await hearing.done; }
    if (busy) return { error: "busy" };
    busy = true;
    const wasPaused = io.paused();
    let rate = 0, alone = false;      // what there is to put back
    let link = null;                  // open while there is a page to record: see recorder.js
    try {
      const no = await refused(io, wait);
      if (no) return { error: no };
      io.pause();
      io.alone(alone = true);
      rate = io.rate(1);
      if (!(await arrive(io, Math.max(0, start - LEAD)))) return { error: "slow" };
      const open = await tell("open", { crop: await io.crop() });
      if (open.error) return open;
      link = chrome.runtime.connect({ name: "recording" });
      io.play();
      const limit = Date.now() + (end - start + LEAD + TAIL) * 1000 + 8000;
      let zero = null;                               // second of the film at second 0 of the recording
      for (;;) {
        await sleep(40);
        const now = io.clock();
        const at = (Date.now() - open.at) / 1000;
        if (now && now.t >= start && !io.paused()) zero = now.t - at;
        if (now && zero !== null && now.t >= end + TAIL) break;
        if (Date.now() > limit) { await tell("close", { cancel: true }); return { error: "slow" }; }
      }
      const from = Math.max(0, start - zero), until = end - zero;
      const got = await tell("close", { from, until });
      return got.error ? got : { ...got, from, until };
    } finally {
      busy = false;
      if (link) link.disconnect();
      if (alone) io.alone(false);
      if (rate) io.rate(rate);
      if (wasPaused) io.pause(); else io.play();
    }
  }

  // The sound of what is playing, from where the film is: it isn't moved. It takes the
  // time it lasts. A pause or a jump ends it; if there was little, it starts over after
  // the jump. → {audio, from, until, at} (base64; the good part inside the audio, in
  // seconds, and the second of the film where that part begins) or {error}
  async function hear(io, secs, wait) {
    if (busy) return { error: "busy" };
    if (io.quiet()) return { error: "muted" };
    busy = true;
    const me = hearing = { enough: false };
    let over;
    me.done = new Promise((ok) => { over = ok; });
    const wasPaused = io.paused();
    let rate = 0, link = null;
    try {
      const no = await refused(io, wait);
      if (no) { if (!wasPaused) io.play(); return { error: no }; }
      rate = io.rate(1);
      const open = await tell("open", { crop: null });
      if (open.error) { if (!wasPaused) io.play(); return open; }
      link = chrome.runtime.connect({ name: "recording" });
      io.play();
      // zero: as in line(), when this part began, and now: it may take a moment to move
      let zero = null, last = 0, from = 0, at = 0, stopped = false;
      const since = Date.now();
      while (!me.enough) {
        await sleep(100);
        const now = io.clock();
        const t = (Date.now() - open.at) / 1000;
        stopped = !!now && io.paused() && Date.now() - since > 1500;      // the person did
        if (stopped || t > MOST) break;
        const still = zero !== null && now && Math.abs(now.t - t - zero) < 0.5;
        if (!still) {
          if (zero !== null && at - from >= BIT) break;
          zero = now && !io.paused() ? now.t - t : null;
          from = at = t;
          continue;
        }
        at = t;
        last = now.t - t;
        io.left(Math.max(0, Math.round(secs - (at - from))));
        if (at - from >= secs) break;
      }
      if (!stopped && wasPaused) io.pause();
      if (zero === null || at - from < BIT) { await tell("close", { cancel: true }); return { error: "moved" }; }
      const got = await tell("close", { from, until: at });
      return got.error ? got : { audio: got.audio, from, until: at, at: from + last };
    } finally {
      busy = false;
      hearing = null;
      if (link) link.disconnect();
      if (rate && rate !== 1) io.rate(rate);      // from 1, any other is what they want now
      over();
    }
  }

  return { line, hear };
})();
