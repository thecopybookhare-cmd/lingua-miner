// The LinguaMiner extension: the extension icon turns the LinguaMiner subtitles
// on and off in that tab. The badge says "off" when they are off. And on install
// it opens the page that tells you what is missing: without the LinguaMiner app,
// the extension shows nothing on its own.
const WELCOME = "https://thecopybookhare-cmd.github.io/lingua-miner/extension.html";

chrome.runtime.onInstalled.addListener(({ reason }) => {
  if (reason === "install") chrome.tabs.create({ url: WELCOME });   // on update, no
});

chrome.action.onClicked.addListener(async (tab) => {
  if (!tab || tab.id === undefined) return;
  try {
    const r = await chrome.tabs.sendMessage(tab.id, { type: "toggle" });
    await chrome.action.setBadgeText({ tabId: tab.id, text: r && r.enabled === false ? "off" : "" });
  } catch (e) {
    // not a Netflix or Disney+ tab: there is nothing to turn on
  }
});
