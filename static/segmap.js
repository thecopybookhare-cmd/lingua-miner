// Recolocar índices de línea cuando la transcripción crece por delante.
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
  const SegMap = { remap };
  if (typeof module !== "undefined" && module.exports) module.exports = SegMap;
  if (typeof window !== "undefined") window.SegMap = SegMap;
})();
