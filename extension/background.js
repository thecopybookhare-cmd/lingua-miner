// The LinguaMiner extension: what the icon does, and permission to record.
//
// The icon turns the LinguaMiner subtitles on and off in that tab; the badge says
// "off" when they are off. When a card is waiting to record its line, that same
// click is what lets it: Chrome only allows recording a tab after a click on the
// icon (or its shortcut), once per visit to the site.
//
// On install it opens the page that tells you what is missing: without the
// LinguaMiner app, the extension shows nothing on its own.
const WELCOME = "https://thecopybookhare-cmd.github.io/lingua-miner/extension.html";

chrome.runtime.onInstalled.addListener(({ reason }) => {
  if (reason === "install") chrome.tabs.create({ url: WELCOME });   // on update, no
});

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
  if (waiting.has(tab.id) || late.get(tab.id) > Date.now()) allow(tab.id); else toggle(tab.id);
});

async function toggle(tabId) {
  try {
    const r = await chrome.tabs.sendMessage(tabId, { type: "toggle" });
    badge(tabId, r && r.enabled === false ? "off" : "");
  } catch (e) {
    // not a Netflix or Disney+ tab: there is nothing to turn on
  }
}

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
const toPage = (tabId, m) => chrome.tabs.sendMessage(tabId, m).catch(() => {});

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

// ---------- what record.js asks for ----------
const ASKED = {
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
