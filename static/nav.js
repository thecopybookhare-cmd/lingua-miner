// Lógica de navegación de LinguaMiner: rutas, historial, barra lateral y teclas.
// Funciones puras: no tocan el DOM ni el almacenamiento. Las usa app.js.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LMNav = api;
})(typeof self !== "undefined" ? self : this, function () {
  const PAGES = ["biblioteca", "netflix", "lector", "palabras", "estadisticas", "nivel",
    "tutoriales", "ajustes"];
  const WIDE = 1100;
  const NARROW = 760;

  // "#ajustes/anki" -> {page: "ajustes", section: "anki"}; lo desconocido es Biblioteca.
  function parseHash(hash) {
    const raw = String(hash || "").replace(/^#/, "").toLowerCase();
    const [page, section] = raw.split("/");
    if (!PAGES.includes(page)) return { page: "biblioteca", section: null };
    return { page, section: section || null };
  }

  function hashFor(page, section = null) {
    return "#" + page + (section ? "/" + section : "");
  }

  // Dónde vive una sesión abierta: los libros, en Lector; los vídeos, en Biblioteca.
  function homeOf(view) {
    return view === "reader" ? "lector" : "biblioteca";
  }

  // Qué hay que hacer para pasar de `current` a `target` (atrás/adelante del historial).
  // Solo Biblioteca y Lector abren o cierran: en las demás páginas la sesión espera.
  function reconcile(target, current) {
    const go = { page: target.page, open: null, close: false };
    if (target.page !== "biblioteca" && target.page !== "lector") return go;
    if (!target.session) return { ...go, close: !!current.session };
    // la otra lista (Biblioteca con un libro abierto detrás) no es la suya
    if (target.page !== homeOf(target.view) || target.session === current.session) return go;
    return { ...go, open: target.session };
  }

  function layoutFor(width) {
    if (width >= WIDE) return "wide";
    if (width >= NARROW) return "medium";
    return "narrow";
  }

  // state: {pref: "shown"|"hidden", auto, overlay}. Devuelve uno nuevo.
  function sidebarStep(state, event, layout) {
    const s = { pref: state.pref, auto: state.auto, overlay: state.overlay };
    switch (event.type) {
      case "toggle":
        if (layout === "narrow") s.overlay = !s.overlay;
        else {
          // Fuera de narrow, el botón invierte lo que se ve.
          s.pref = sidebarShown(state, layout) ? "hidden" : "shown";
          s.auto = false;
        }
        break;
      case "openSession":
        if (layout !== "wide") {
          s.auto = true;
          s.overlay = false;
        }
        break;
      case "closeSession":
        s.auto = false;
        break;
      case "choose":
      case "escape":
        s.overlay = false;
        break;
    }
    return s;
  }

  function sidebarShown(state, layout) {
    if (layout === "narrow") return state.overlay;
    return state.pref === "shown" && !state.auto;
  }

  // Mac: Control+Comando+S. Resto: Control+Mayúsculas+S.
  function isSidebarShortcut(e, isMac) {
    if (String(e.key).toLowerCase() !== "s") return false;
    if (isMac) return !!e.ctrlKey && !!e.metaKey && !e.shiftKey && !e.altKey;
    return !!e.ctrlKey && !!e.shiftKey && !e.metaKey && !e.altKey;
  }

  // A qué vista van las teclas del reproductor/lector: la que está a la vista.
  function keysTarget({ page, view, blocked }) {
    if (blocked || (view !== "player" && view !== "reader")) return null;
    return page === homeOf(view) ? view : null;
  }

  return {
    PAGES, parseHash, hashFor, homeOf, reconcile, layoutFor,
    sidebarStep, sidebarShown, isSidebarShortcut, keysTarget,
  };
});
