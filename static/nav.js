// LinguaMiner's navigation logic: routes, history, sidebar and keys.
// Pure functions: they don't touch the DOM or storage. app.js uses them.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LMNav = api;
})(typeof self !== "undefined" ? self : this, function () {
  const PAGES = ["biblioteca", "netflix", "lector", "palabras", "estadisticas", "nivel",
    "tutoriales", "ajustes"];
  const WIDE = 1100;
  const NARROW = 760;

  // "#ajustes/anki" -> {page: "ajustes", section: "anki"}; anything unknown is Library.
  function parseHash(hash) {
    const raw = String(hash || "").replace(/^#/, "").toLowerCase();
    const [page, section] = raw.split("/");
    if (!PAGES.includes(page)) return { page: "biblioteca", section: null };
    return { page, section: section || null };
  }

  function hashFor(page, section = null) {
    return "#" + page + (section ? "/" + section : "");
  }

  // Where an open session lives: books in Reader; videos in Library.
  function homeOf(view) {
    return view === "reader" ? "lector" : "biblioteca";
  }

  // What has to be done to go from `current` to `target` (history back/forward).
  // Only Library and Reader open or close: on other pages the session waits.
  function reconcile(target, current) {
    const go = { page: target.page, open: null, close: false };
    if (target.page !== "biblioteca" && target.page !== "lector") return go;
    if (!target.session) return { ...go, close: !!current.session };
    // the other list (Library with a book open behind) isn't its own
    if (target.page !== homeOf(target.view) || target.session === current.session) return go;
    return { ...go, open: target.session };
  }

  function layoutFor(width) {
    if (width >= WIDE) return "wide";
    if (width >= NARROW) return "medium";
    return "narrow";
  }

  // state: {pref: "shown"|"hidden", auto, overlay}. Returns a new one.
  function sidebarStep(state, event, layout) {
    const s = { pref: state.pref, auto: state.auto, overlay: state.overlay };
    switch (event.type) {
      case "toggle":
        if (layout === "narrow") s.overlay = !s.overlay;
        else {
          // Outside narrow, the button inverts what's visible.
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

  // Mac: Control+Command+S. Others: Control+Shift+S.
  function isSidebarShortcut(e, isMac) {
    if (String(e.key).toLowerCase() !== "s") return false;
    if (isMac) return !!e.ctrlKey && !!e.metaKey && !e.shiftKey && !e.altKey;
    return !!e.ctrlKey && !!e.shiftKey && !e.metaKey && !e.altKey;
  }

  // Which view the player/reader keys go to: the one in view.
  function keysTarget({ page, view, blocked }) {
    if (blocked || (view !== "player" && view !== "reader")) return null;
    return page === homeOf(view) ? view : null;
  }

  return {
    PAGES, parseHash, hashFor, homeOf, reconcile, layoutFor,
    sidebarStep, sidebarShown, isSidebarShortcut, keysTarget,
  };
});
