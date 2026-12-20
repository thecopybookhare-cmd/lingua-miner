// La extensión de LinguaMiner: la parte que corre dentro de la página (mundo MAIN).
//
// Es el único sitio desde el que se llega al reproductor de Netflix. Netflix
// se cuelga (error M7375) si una extensión cambia video.currentTime, así que
// los saltos pasan por su propio reproductor: el de la sesión de
// reproducción más reciente. content.js lo pide con un evento del DOM.
(() => {
  // con dos copias instaladas, cada salto se pediría dos veces (ver content.js)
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
      // se avisa abajo
    }
    document.dispatchEvent(new CustomEvent("linguaminer:seek-failed"));
  });
})();
