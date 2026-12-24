// La extensión de LinguaMiner: el icono de la extensión enciende y apaga los
// subtítulos de LinguaMiner en esa pestaña. La insignia dice «off» cuando
// están apagados. Y al instalarla abre la página que cuenta qué falta: sin la
// app LinguaMiner, la extensión sola no enseña nada.
const WELCOME = "https://thecopybookhare-cmd.github.io/lingua-miner/extension.html";

chrome.runtime.onInstalled.addListener(({ reason }) => {
  if (reason === "install") chrome.tabs.create({ url: WELCOME });   // al actualizar, no
});

chrome.action.onClicked.addListener(async (tab) => {
  if (!tab || tab.id === undefined) return;
  try {
    const r = await chrome.tabs.sendMessage(tab.id, { type: "toggle" });
    await chrome.action.setBadgeText({ tabId: tab.id, text: r && r.enabled === false ? "off" : "" });
  } catch (e) {
    // no es una pestaña de Netflix ni de Disney+: no hay nada que encender
  }
});
