// La extensión de LinguaMiner en Disney+: la parte que corre dentro de la
// página (mundo MAIN). En Netflix es page.js.
//
// En Disney+ el <video> no sabe por dónde va la película: cuenta desde otro
// sitio y cambia en cada salto (24-dic-2026: 243 s con la película en el 320),
// y escribirle el tiempo no hace nada. Lo sabe su reproductor, <disney-web-player>
// .mediaPlayer, en milisegundos; también por él van los saltos y la pausa.
// content.js pregunta la hora con un evento del DOM y se contesta en el acto.
(() => {
  // con dos copias instaladas, cada salto se pediría dos veces (ver content.js)
  const root = document.documentElement;
  if (root.hasAttribute("data-linguaminer-page")) return;
  root.setAttribute("data-linguaminer-page", "1");

  const player = () => {
    const el = document.querySelector("disney-web-player");
    return (el && el.mediaPlayer) || null;
  };

  // La hora del reproductor avanza a tirones de 250 ms; la del <video>, seguida.
  // La diferencia entre las dos es fija entre salto y salto: como la primera
  // solo puede ir atrasada, vale la mayor de las últimas.
  const WINDOW = 800;              // ms: tres tirones
  const JUMP = 400;                // ms: más que un tirón es que hubo un salto
  let diffs = [];                  // [{at, d}]
  function filmTime(head, video) {
    const now = performance.now();
    const d = head - video.currentTime * 1000;
    if (diffs.length && Math.abs(d - Math.max(...diffs.map((x) => x.d))) > JUMP) diffs = [];
    // en pausa no hay más tirones: lo último que se supo es lo bueno
    if (!video.paused) diffs = diffs.filter((x) => now - x.at < WINDOW);
    if (!video.paused || !diffs.length) diffs.push({ at: now, d });
    return video.currentTime * 1000 + Math.max(...diffs.map((x) => x.d));
  }

  document.addEventListener("linguaminer:ask-clock", () => {
    const p = player();
    const info = p && p.timeline && p.timeline.info;
    const video = [...document.querySelectorAll("disney-web-player video")]
      .find((v) => v.readyState > 0);
    if (!info || !video || !Number.isFinite(info.playheadPositionMs)) return;
    document.dispatchEvent(new CustomEvent("linguaminer:clock", { detail: JSON.stringify({
      t: filmTime(info.playheadPositionMs, video) / 1000,
      dur: Number.isFinite(info.programDurationMs) ? info.programDurationMs / 1000 : null,
    }) }));
  });

  const order = (name, fn) => document.addEventListener(`linguaminer:${name}`, (e) => {
    try {
      const r = fn(player(), e);
      if (r && r.catch) r.catch(() => {});     // Disney+ lo deja a medias si se salta otra vez
    } catch (err) {
      if (name === "seek") document.dispatchEvent(new CustomEvent("linguaminer:seek-failed"));
    }
  });
  order("seek", (p, e) => p.seek(Math.max(0, Math.round(Number(e.detail) || 0))));
  order("play", (p) => p.play());
  order("pause", (p) => p.pause());
})();
