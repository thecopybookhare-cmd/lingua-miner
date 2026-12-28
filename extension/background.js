// The LinguaMiner extension: what the icon does, and permission to record.
//
// The icon turns the LinguaMiner subtitles on and off in that tab; the badge says
// "off" when they are off. When a card is waiting to record its line, that same
// click is what lets it: Chrome only allows recording a tab after a click on the
// icon (or its shortcut), once per visit to the site.
//
// On any page that isn't Netflix or Disney+, LinguaMiner isn't there until that click,
// which is also what lets it in (activeTab): it looks for the video and goes over it.
//
// On install it opens the page that tells you what is missing: without the
// LinguaMiner app, the extension shows nothing on its own.
const WELCOME = "https://thecopybookhare-cmd.github.io/lingua-miner/extension.html";

chrome.runtime.onInstalled.addListener(({ reason }) => {
  if (reason === "install") chrome.tabs.create({ url: WELCOME });   // on update, no
  hello();
});
chrome.runtime.onStartup.addListener(hello);

// Chrome doesn't tell the app which extensions it has: this one says it is here, and
// nothing else. Without it, the app kept asking for it until a video was opened.
// For about a minute: the app, just opened, takes a few seconds to answer. Reading the
// port each time also keeps Chrome from stopping this page between tries.
async function hello() {
  for (let left = 20; left > 0; left--) {
    try {
      const { port } = await chrome.storage.local.get({ port: 8977 });
      await fetch(`http://127.0.0.1:${port}/api/extension/hello`, { method: "POST" });
      return;
    } catch (e) {
      await new Promise((ok) => setTimeout(ok, 3000));
    }
  }
  // the app is closed: the next time Chrome starts, or when it opens over a video
}

const waiting = new Set();         // tabs where a card is waiting for the click
const late = new Map();            // where one has just stopped, and until when the click is for it
const LATE_MS = 15000;

function badge(tabId, text) {
  chrome.action.setBadgeText({ tabId, text }).catch(() => {});
}
function wait(tabId, on) {
  if (on) waiting.add(tabId); else waiting.delete(tabId);
  late.delete(tabId);
  badge(tabId, on ? "!" : "");
}
chrome.tabs.onRemoved.addListener((tabId) => { waiting.delete(tabId); late.delete(tabId); });

chrome.action.onClicked.addListener((tab) => {
  if (!tab || tab.id === undefined) return;
  if (waiting.has(tab.id) || late.get(tab.id) > Date.now()) allow(tab.id);
  // (the store's copy has no chrome.scripting: it is only for the sites it names)
  else if (chrome.scripting && /^https?:/.test(tab.url || "") && !OWN.test(tab.url)) anyPage(tab.id);
  else toggle(tab.id);
});
const OWN = /^https:\/\/www\.(netflix|disneyplus)\.com\//;

async function toggle(tabId, frameId) {
  try {
    const r = await chrome.tabs.sendMessage(tabId, { type: "toggle" }, { frameId });
    badge(tabId, r && r.enabled === false ? "off" : "");
  } catch (e) {
    // not a Netflix or Disney+ tab: there is nothing to turn on
  }
}

// ---------- any other page ----------
// Every frame of the tab that can be reached says what it has (web-video.js): a video,
// and the frames of other sites, which can't be looked into without permission.
function look(tabId, then) {
  chrome.scripting.executeScript(
    { target: { tabId, allFrames: true }, files: ["web-video.js"], injectImmediately: true },
    (got) => {
      const failed = chrome.runtime.lastError || !got;       // a page of Chrome's own, or left behind
      then(failed ? [] : got.filter((r) => r.result).map((r) => ({ id: r.frameId, ...r.result })));
    });
}

// Where the video is. locked: a player of another site, larger than what there is here;
// sealed: one that can't be entered even with permission.
function choose(seen) {
  const film = seen.filter((f) => f.film).sort((a, b) =>
    b.film.playing - a.film.playing || b.film.secs - a.film.secs || b.film.area - a.film.area)[0];
  const reached = new Set(seen.map((f) => f.origin));
  const frames = seen.flatMap((f) => f.frames), sealed = frames.some((x) => x.sealed && x.player);
  const locked = frames.filter((x) => !x.sealed && !reached.has(x.origin))
    .sort((a, b) => b.player - a.player || b.area - a.area)[0];
  if (film && (!locked || film.film.playing || film.film.area >= locked.area)) return { film };
  return { locked, sealed };
}
const hostOf = (locked) => (locked ? new URL(locked.origin).hostname : "");

function anyPage(tabId) {
  look(tabId, (seen) => {
    if (!seen.length) return;
    const on = seen.find((f) => f.on);
    const { film, locked, sealed } = choose(seen);
    if (on) toggle(tabId, on.id);
    else if (film) start(tabId, film.id, seen);
    else if (!locked && sealed) say(tabId, "blocked");
    else if (!locked) waitFor(tabId, {});
    else {
      // Here and not later: Chrome only takes the question from the click itself, and
      // the first answer to it still counts.
      chrome.permissions.request({ origins: [`${locked.origin}/*`] }, (yes) => {
        const no = chrome.runtime.lastError || !yes;
        if (no) say(tabId, "denied", hostOf(locked)); else settle(tabId, {});
      });
      say(tabId, "asking", hostOf(locked));
    }
  });
}

// Without the click at hand: over the video if it can be reached; if not, it waits.
// site: only if the tab is still there. Another one needs its own click, even if the
// person allowed it some day.
function settle(tabId, { site, ...how }) {
  look(tabId, (seen) => {
    if (!seen.length || (site && !seen.some((f) => f.id === 0 && f.origin === site))) return;
    const { film, locked } = choose(seen);
    if (film) start(tabId, film.id, seen); else waitFor(tabId, { ...how, host: hostOf(locked) });
  });
}

async function put(tabId, frameId) {
  const target = { tabId, frameIds: [frameId] };
  // reads the page's subtitles, in the page's own world
  chrome.scripting.executeScript({ target, files: ["page-web-subs.js"], world: "MAIN", injectImmediately: true }).catch(() => {});
  await chrome.scripting.executeScript({ target, files: ["record.js", "web-site.js", "content.js"], injectImmediately: true });
}
async function start(tabId, frameId, seen) {
  try {
    await put(tabId, frameId);
    for (const f of seen) if (f.here && f.id !== frameId) toPage(tabId, { type: "rest" }, f.id);
    toPage(tabId, { type: "start" }, frameId);
    badge(tabId, "");
  } catch (e) {
    // the frame is no longer there
  }
}
// the page itself says things and waits, even if the video turns up in a frame
async function top(tabId, m) {
  try {
    await put(tabId, 0);
    toPage(tabId, m, 0);
  } catch (e) {
    // the page is no longer there
  }
}
const say = (tabId, what, host) => top(tabId, { type: "say", what, host });
const waitFor = (tabId, how) => top(tabId, { type: "wait", ...how });

// The page with the video goes on to another one (the next episode). In the same site,
// the click still counts: it goes on there without another.
const GONE_MS = 25000;
function follow(tabId, site) {
  const arrived = (id, change) => {
    if (id !== tabId || change.status !== "complete") return;
    chrome.tabs.onUpdated.removeListener(arrived);
    settle(tabId, { quiet: true, site });
  };
  chrome.tabs.onUpdated.addListener(arrived);
  setTimeout(() => chrome.tabs.onUpdated.removeListener(arrived), GONE_MS);
  // it may only be the frame of the player, and the page stays
  setTimeout(() => settle(tabId, { quiet: true, site }), 1500);
}

const passes = new Map();          // for overlay.html: {pass → tab}, each good once

// The first time ever, Chrome also asks whether LinguaMiner may record. It is an
// optional permission so that installing doesn't ask for more than it needs.
async function allow(tabId) {
  // nothing before this line: Chrome only takes it from the click itself
  const answer = chrome.permissions.request({ permissions: ["tabCapture"] }).catch(() => false);
  if (!chrome.tabCapture) toPage(tabId, { type: "record-allowed", asking: true });
  const yes = await answer;
  const ready = yes && !!(await streamId(tabId));
  // a click from before having the permission doesn't count for Chrome: one more
  if (ready || !yes) wait(tabId, false);
  else if (late.has(tabId)) late.set(tabId, Date.now() + LATE_MS);
  toPage(tabId, { type: "record-allowed", ready, again: yes && !ready });
}
const toPage = (tabId, m, frameId) => chrome.tabs.sendMessage(tabId, m, { frameId }).catch(() => {});

// "" if Chrome doesn't allow it yet. Each one is good for a single recording.
function streamId(tabId) {
  return new Promise((ok) => {
    if (!chrome.tabCapture) { ok(""); return; }
    chrome.tabCapture.getMediaStreamId({ targetTabId: tabId }, (id) => {
      ok(chrome.runtime.lastError ? "" : id || "");
    });
  });
}

const recorderOpen = async () =>
  (await chrome.runtime.getContexts({ contextTypes: ["OFFSCREEN_DOCUMENT"] })).length > 0;

// ---------- what record.js, content.js and overlay.js ask for ----------
const ASKED = {
  async pass(tabId) {
    const pass = crypto.randomUUID();
    passes.set(pass, tabId);
    if (passes.size > 20) passes.delete(passes.keys().next().value);
    return { pass };
  },
  async "use-pass"(tabId, m) {
    const good = passes.get(m.pass) === tabId;
    passes.delete(m.pass);
    return { good };
  },
  async tab(tabId) {
    return { title: (await chrome.tabs.get(tabId)).title || "" };
  },
  look: (tabId) => new Promise((ok) => look(tabId, (seen) => {
    const { film, locked } = choose(seen);
    if (film) start(tabId, film.id, seen);
    ok({ found: !!film, host: hostOf(locked) });
  })),
  async gone(tabId, m) { follow(tabId, String(m.site || "-")); return {}; },
  async can(tabId, m) {
    const ready = !!(await streamId(tabId));
    if (!ready && m.wait) wait(tabId, true);
    return { ready, known: !!chrome.tabCapture };
  },
  async "stop-waiting"(tabId, m) {
    wait(tabId, false);
    if (m.late) late.set(tabId, Date.now() + LATE_MS);
    return {};
  },
  async open(tabId, m) {
    if (!(await recorderOpen())) {
      await chrome.offscreen.createDocument({ url: "recorder.html", reasons: ["USER_MEDIA"],
        justification: "Record the sentence of the card being made" });
    }
    // the last thing: it expires in a few seconds
    const id = await streamId(tabId);
    if (!id) return { error: "not-allowed" };
    return chrome.runtime.sendMessage({ dest: "recorder", type: "open", streamId: id, crop: m.crop });
  },
  async close(_tabId, m) {
    try {
      return await chrome.runtime.sendMessage({ ...m, dest: "recorder" });
    } finally {
      await chrome.offscreen.closeDocument().catch(() => {});
    }
  },
};
chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (!m || m.dest !== "background") return;
  if (m.type === "left") chrome.offscreen.closeDocument().catch(() => {});   // recorder.js says so
  if (!sender.tab || !Object.hasOwn(ASKED, m.type)) return;
  ASKED[m.type](sender.tab.id, m).then(reply, (e) => reply({ error: String((e && e.message) || e) }));
  return true;
});
