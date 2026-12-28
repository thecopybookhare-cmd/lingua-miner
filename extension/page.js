// The LinguaMiner extension: the part that runs inside the page (MAIN world).
//
// It is the only place from which the Netflix player can be reached. Netflix
// hangs (error M7375) if an extension changes video.currentTime, so seeks go
// through its own player: the one of the most recent playback session. content.js
// asks for it with a DOM event.
(() => {
  // with two copies installed, each seek would be requested twice (see content.js)
  const root = document.documentElement;
  if (root.hasAttribute("data-linguaminer-page")) return;
  root.setAttribute("data-linguaminer-page", "1");

  function player() {
    try {
      const vp = window.netflix.appContext.state.playerApp.getAPI().videoPlayer;
      const ids = vp.getAllPlayerSessionIds() || [];
      return ids.length ? vp.getVideoPlayerBySessionId(ids[ids.length - 1]) : null;
    } catch (e) {
      return null;
    }
  }

  document.addEventListener("linguaminer:seek", (e) => {
    const ms = Math.max(0, Math.round(Number(e.detail) || 0));
    const p = player();
    try {
      if (p) { p.seek(ms); return; }
    } catch (err) {
      // reported below
    }
    document.dispatchEvent(new CustomEvent("linguaminer:seek-failed"));
  });
})();
