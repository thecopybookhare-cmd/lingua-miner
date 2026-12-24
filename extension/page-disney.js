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

  // hay otro <video> delante, vacío o con lo último que puso (content.js elige igual)
  function theVideo() {
    const all = [...document.querySelectorAll("disney-web-player video")].filter((v) => v.readyState > 0);
    return all.find((v) => v.classList.contains("hive-video")) || all.find((v) => !v.paused) || all[0] || null;
  }
  const player = () => {
    const v = theVideo();
    const el = (v && v.closest("disney-web-player")) || document.querySelector("disney-web-player");
    return (el && el.mediaPlayer) || null;
  };

  // La hora del reproductor avanza a tirones de 250 ms; la del <video>, seguida.
  // La diferencia entre las dos es fija entre salto y salto: como la primera
  // solo puede ir atrasada, vale la mayor de las últimas.
  // Las últimas se cuentan en tiempo de vídeo: en pausa no caducan. Si caducaran,
  // al reanudar la hora volvía atrás un tirón, y la auto-pausa saltaba otra vez.
  const WINDOW = 800;              // ms: tres tirones
  const JUMP = 400;                // ms: más que un tirón es que hubo un salto
  let diffs = [];                  // [{at, d}]
  function filmTime(head, video) {
    const now = video.currentTime * 1000;
    const d = head - now;
    if (diffs.length && Math.abs(d - Math.max(...diffs.map((x) => x.d))) > JUMP) diffs = [];
    diffs = diffs.filter((x) => Math.abs(now - x.at) < WINDOW);
    // en pausa no hay más tirones: lo último que se supo es lo bueno
    if (!video.paused || !diffs.length) diffs.push({ at: now, d });
    return now + Math.max(...diffs.map((x) => x.d));
  }

  document.addEventListener("linguaminer:ask-clock", () => {
    const p = player();
    const info = p && p.timeline && p.timeline.info;
    const video = theVideo();
    if (!info || !video || !Number.isFinite(info.playheadPositionMs)) return;
    document.dispatchEvent(new CustomEvent("linguaminer:clock", { detail: JSON.stringify({
      t: filmTime(info.playheadPositionMs, video) / 1000,
      dur: Number.isFinite(info.programDurationMs) ? info.programDurationMs / 1000 : null,
    }) }));
  });

  let last = 0;                    // el último salto pedido
  const order = (name, fn) => document.addEventListener(`linguaminer:${name}`, (e) => {
    const n = name === "seek" ? ++last : 0;
    const failed = () => {         // Disney+ deja a medias un salto si se pide otro: ese no cuenta
      if (n && n === last) document.dispatchEvent(new CustomEvent("linguaminer:seek-failed"));
    };
    try {
      const r = fn(player(), e);
      if (r && r.catch) r.catch(failed);
    } catch (err) {
      failed();
    }
  });
  order("seek", (p, e) => p.seek(Math.max(0, Math.round(Number(e.detail) || 0))));
  order("play", (p) => p.play());
  order("pause", (p) => p.pause());
})();
