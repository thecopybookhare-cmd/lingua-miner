// The arithmetic of the Statistics charts: days, sums, scales and dates.
// Pure functions: they don't touch the DOM. pages.js uses them.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LMCharts = api;
})(typeof self !== "undefined" ? self : this, function () {
  // Dates are in UTC: in local time, the clock change repeats or skips a day.
  const DAY = 86400000;
  const parse = (iso) => Date.parse(iso + "T00:00:00Z");
  const iso = (ms) => new Date(ms).toISOString().slice(0, 10);

  // The `count` days ending at `end`, with what there was on each (or zero).
  function perDay(byDay, end, count) {
    const last = parse(end);
    return Array.from({ length: count }, (_, i) => {
      const date = iso(last - (count - 1 - i) * DAY);
      return { date, n: byDay[date] || 0 };
    });
  }

  // The same, with the running total; what came before the window counts too.
  function running(byDay, end, count) {
    const days = perDay(byDay, end, count);
    let total = 0;
    for (const [d, n] of Object.entries(byDay)) if (d < days[0].date) total += n;
    return days.map((d) => ({ ...d, total: (total += d.n) }));
  }

  // Round, whole ticks covering from `lo` to `hi`.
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

  // A line chart's axis: from zero, unless the change would barely be visible.
  function domain(values) {
    const lo = Math.min(...values), hi = Math.max(...values);
    const zero = hi - lo >= hi * 0.35 || hi < 10;
    return { zero, ticks: ticks(zero ? 0 : lo, hi) };
  }

  // Which days get a date underneath: spread out, `most` at most, and always the last.
  function labelled(count, most) {
    const every = Math.max(1, Math.ceil(count / most));
    const out = [];
    for (let i = count - 1; i >= 0; i -= every) out.unshift(i);
    return out;
  }

  return { perDay, running, ticks, domain, labelled, parse };
});
