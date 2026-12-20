// Las cuentas de los gráficos de Estadísticas: días, sumas, escalas y fechas.
// Funciones puras: no tocan el DOM. Las usa pages.js.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LMCharts = api;
})(typeof self !== "undefined" ? self : this, function () {
  // Las fechas van en UTC: en hora local, el cambio de hora repite o se salta un día.
  const DAY = 86400000;
  const parse = (iso) => Date.parse(iso + "T00:00:00Z");
  const iso = (ms) => new Date(ms).toISOString().slice(0, 10);

  // Los `count` días que acaban en `end`, con lo que hubo en cada uno (o cero).
  function perDay(byDay, end, count) {
    const last = parse(end);
    return Array.from({ length: count }, (_, i) => {
      const date = iso(last - (count - 1 - i) * DAY);
      return { date, n: byDay[date] || 0 };
    });
  }

  // Lo mismo, con el total acumulado; lo de antes de la ventana también cuenta.
  function running(byDay, end, count) {
    const days = perDay(byDay, end, count);
    let total = 0;
    for (const [d, n] of Object.entries(byDay)) if (d < days[0].date) total += n;
    return days.map((d) => ({ ...d, total: (total += d.n) }));
  }

  // Marcas redondas y enteras que cubren de `lo` a `hi`.
  function ticks(lo, hi) {
    if (hi <= lo) hi = lo + 1;
    const raw = (hi - lo) / 4;
    const mag = 10 ** Math.floor(Math.log10(Math.max(raw, 1)));
    const step = Math.max(1, [1, 2, 5, 10].map((k) => k * mag).find((s) => s >= raw));
    const out = [];
    for (let v = Math.floor(lo / step) * step; ; v += step) {
      out.push(v);
      if (v >= hi) return out;
    }
  }

  // El eje de una línea: desde cero, salvo que lo que cambia apenas se viera.
  function domain(values) {
    const lo = Math.min(...values), hi = Math.max(...values);
    const zero = hi - lo >= hi * 0.35 || hi < 10;
    return { zero, ticks: ticks(zero ? 0 : lo, hi) };
  }

  // Qué días llevan fecha debajo: repartidos, `most` como mucho, y siempre el último.
  function labelled(count, most) {
    const every = Math.max(1, Math.ceil(count / most));
    const out = [];
    for (let i = count - 1; i >= 0; i -= every) out.unshift(i);
    return out;
  }

  return { perDay, running, ticks, domain, labelled, parse };
});
