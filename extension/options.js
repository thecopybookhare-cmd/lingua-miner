const input = document.getElementById("port");
chrome.storage.local.get({ port: 8977 }, (v) => { input.value = v.port; });
document.getElementById("save").onclick = () => {
  const port = Math.min(65535, Math.max(1, parseInt(input.value, 10) || 8977));
  chrome.storage.local.set({ port }, () => {
    input.value = port;
    document.getElementById("ok").textContent = "✓ saved — reload the Netflix tab";
  });
};
