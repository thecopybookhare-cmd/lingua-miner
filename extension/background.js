// La extensión de LinguaMiner: el icono de la extensión enciende y apaga los
// subtítulos de LinguaMiner en esa pestaña. La insignia dice «off» cuando
// están apagados.
chrome.action.onClicked.addListener(async (tab) => {
  if (!tab || tab.id === undefined) return;
  try {
    const r = await chrome.tabs.sendMessage(tab.id, { type: "toggle" });
    await chrome.action.setBadgeText({ tabId: tab.id, text: r && r.enabled === false ? "off" : "" });
  } catch (e) {
    // no es una pestaña de Netflix: no hay nada que encender
  }
});
