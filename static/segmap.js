// Recolocar índices de línea cuando la transcripción crece por delante.
// Con la transcripción en vivo llegan líneas de ANTES de las que ya había y
// los números de línea se corren: la línea de siempre es la que tiene el mismo
// `start`, no la que tiene el mismo número.
(function () {
  // remap(oldSegs, newSegs) → (i) => j: índice nuevo de la línea vieja i
  // (por su inicio), o -1 si ya no está.
  function remap(oldSegs, newSegs) {
    const byStart = new Map();
    newSegs.forEach((s, j) => { if (!byStart.has(s.start)) byStart.set(s.start, j); });
    return (i) => {
      const s = oldSegs[i];
      if (!s) return -1;
      const j = byStart.get(s.start);
      return j === undefined ? -1 : j;
    };
  }
  const SegMap = { remap };
  if (typeof module !== "undefined" && module.exports) module.exports = SegMap;
  if (typeof window !== "undefined") window.SegMap = SegMap;
})();
