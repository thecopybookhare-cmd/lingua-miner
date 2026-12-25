// The LinguaMiner extension: the recording of one line, seen from the show's page.
// content.js uses it (same isolated world). It takes the video to the start of the
// line, records the tab while it plays, and leaves things as they were.
//
// io is what content.js lends: clock() → {t} or null, ready(), paused(), play(),
// pause(), seek(t), rate(r) → the previous one, crop() (null: only sound), alone(on) →
// only the video shows, and ask(state).
var LMRecord = (() => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const tell = (type, more) => chrome.runtime.sendMessage({ ...more, dest: "background", type })
    .then((r) => r || { error: "no-answer" }, (e) => ({ error: String((e && e.message) || e) }));

  const WAIT_MS = 25000;           // for each click on the icon
  const WAIT_AGAIN_MS = 8000;      // whoever knows it and let the last notice go by: don't insist as much
  const SEEK_MS = 10000;           // Disney+ may load again
  const LEAD = 0.2, TAIL = 0.3;    // seconds of air around the line
  let busy = false;
  let allowed = null;              // who is waiting for the click
  let ignored = false;

  chrome.runtime.onMessage.addListener((m) => {
    if (m && m.type === "record-allowed" && allowed) allowed(m);
  });

  // waits for the click on the icon; true if it can record now
  async function permission(io, wait) {
    const now = await tell("can", { wait });
    if (now.ready || !wait) return !!now.ready;
    io.pause();                      // so that the line doesn't go by meanwhile
    io.ask("click");
    let limit = Date.now() + (ignored && now.known ? WAIT_AGAIN_MS : WAIT_MS);
    let answered = false;
    ignored = true;
    try {
      while (Date.now() < limit) {
        const m = await Promise.race([new Promise((ok) => { allowed = ok; }),
                                      sleep(limit - Date.now())]);
        if (!m) return false;                        // time ran out
        limit = Date.now() + WAIT_MS;
        if (m.asking) continue;                      // Chrome's question is on screen
        if (!m.again) {                              // not ready: the answer was no
          answered = true;
          ignored = !m.ready;
          return m.ready;
        }
        io.ask("again");
      }
      return false;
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
    if (busy) return { error: "busy" };
    busy = true;
    const wasPaused = io.paused();
    let rate = 0, alone = false;      // what there is to put back
    let link = null;                  // open while there is a page to record: see recorder.js
    try {
      if (!(await permission(io, wait))) return { error: "not-allowed" };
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

  return { line };
})();
