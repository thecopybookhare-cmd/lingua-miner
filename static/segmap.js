// Arithmetic on the lines, no DOM: which one is playing, which is next and what
// number each gets when the transcription grows at the front.
// With live transcription, lines from BEFORE the existing ones arrive and line
// numbers shift: the same line is the one with the same `start`, not the one
// with the same number.
(function () {
  // remap(oldSegs, newSegs) → (i) => j: new index of old line i
  // (matched by its start), or -1 if it is gone.
  // Two lines with the same start are paired in order: the nth old one with
  // the nth new one with that start.
  function remap(oldSegs, newSegs) {
    const byStart = new Map();                   // start → new indexes
    newSegs.forEach((s, j) => {
      if (!byStart.has(s.start)) byStart.set(s.start, []);
      byStart.get(s.start).push(j);
    });
    const rank = [];                             // nth old one with that start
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
  // In some videos a line starts before the previous one ends
  // (two people talking at once). Taking the first one playing sent you back to
  // the old one as soon as you jumped to the new one, and "next" always repeated
  // the same line.
  const EARLY = 0.25;                            // the seek can land a few hundredths early

  // at(segs, te, cur) → the line playing at te, or -1. If cur is still playing, cur.
  function at(segs, te, cur) {
    const c = segs[cur];
    if (c && te >= c.start - EARLY && te <= c.end) return cur;
    return segs.findIndex((s) => te >= s.start && te <= s.end);
  }

  // next(segs, te, cur) → the line "next" goes to, or -1 if there are no more.
  // In a gap (cur = -1) it searches by time. A line that already played in full
  // inside the current one is skipped: going to it would be going back.
  function next(segs, te, cur) {
    if (cur < 0) return segs.findIndex((s) => s.start > te + 0.05);
    for (let j = cur + 1; j < segs.length; j++) if (segs[j].end > te) return j;
    return -1;
  }
  const SegMap = { remap, at, next };
  if (typeof module !== "undefined" && module.exports) module.exports = SegMap;
  if (typeof window !== "undefined") window.SegMap = SegMap;
})();
