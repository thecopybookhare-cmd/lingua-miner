// Cuentas con las líneas, sin DOM: cuál suena, cuál es la siguiente y qué
// número le toca a cada una cuando la transcripción crece por delante.
// Con la transcripción en vivo llegan líneas de ANTES de las que ya había y
// los números de línea se corren: la línea de siempre es la que tiene el mismo
// `start`, no la que tiene el mismo número.
(function () {
  // remap(oldSegs, newSegs) → (i) => j: índice nuevo de la línea vieja i
  // (por su inicio), o -1 si ya no está.
  // Dos líneas con el mismo inicio se emparejan en orden: la n-ésima vieja con
  // la n-ésima nueva de ese inicio.
  function remap(oldSegs, newSegs) {
    const byStart = new Map();                   // inicio → índices nuevos
    newSegs.forEach((s, j) => {
      if (!byStart.has(s.start)) byStart.set(s.start, []);
      byStart.get(s.start).push(j);
    });
    const rank = [];                             // n-ésima vieja con ese inicio
    const seen = new Map();
    oldSegs.forEach((s, i) => {
      const n = seen.get(s.start) || 0;
      rank[i] = n; seen.set(s.start, n + 1);
    });
    return (i) => {
      const s = oldSegs[i];
      if (!s) return -1;
      const js = byStart.get(s.start);
      return js && js[rank[i]] !== undefined ? js[rank[i]] : -1;
    };
  }
  // Hay vídeos en los que una línea empieza antes de que acabe la anterior
  // (dos que hablan a la vez). Quedarse con la primera que suena devolvía a la
  // vieja nada más saltar a la nueva, y «siguiente» repetía siempre la misma.
  const EARLY = 0.25;                            // el salto puede caer unas centésimas antes

  // at(segs, te, cur) → la línea que suena en te, o -1. Si cur aún suena, es cur.
  function at(segs, te, cur) {
    const c = segs[cur];
    if (c && te >= c.start - EARLY && te <= c.end) return cur;
    return segs.findIndex((s) => te >= s.start && te <= s.end);
  }

  // next(segs, te, cur) → la línea a la que va «siguiente», o -1 si no hay más.
  // En un hueco (cur = -1) se busca por tiempo. Se salta la que ya sonó entera
  // dentro de la actual: ir a ella sería volver atrás.
  function next(segs, te, cur) {
    if (cur < 0) return segs.findIndex((s) => s.start > te + 0.05);
    for (let j = cur + 1; j < segs.length; j++) if (segs[j].end > te) return j;
    return -1;
  }
  const SegMap = { remap, at, next };
  if (typeof module !== "undefined" && module.exports) module.exports = SegMap;
  if (typeof window !== "undefined") window.SegMap = SegMap;
})();
