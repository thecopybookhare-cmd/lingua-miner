// «Best words»: the words of this video most worth a card, and the cards of the ticked
// ones, all in one go. The list is in the side column, next to «Words»; the rec chip and
// a small notice when the film ends also lead to it.
//
// Loaded before app.js: what is here uses its functions only when run (see initBest).

const BEST_MAX = 30;              // words in the list
const BEST_TICKED = 10;           // and how many of them come ticked
const BEST_SHORT = 4, BEST_LONG = 14;      // words in a line: with fewer it says little, with more it's hard to recall
const BEST_AGAIN = 0.5;           // said twice as often in this video, half a point of zipf
const BEST_GRAMMAR = new Set(["ADP", "DET", "PRON", "AUX", "CCONJ", "SCONJ", "PART"]);

const bestEnds = (text) => /[.!?…。！？]["»”’)\]]*\s*$/.test(text || "");

// Is the line a sentence from beginning to end? Subtitles split them.
function bestWhole(segs, i) {
  const { text = "", start } = segs[i], before = segs[i - 1];
  const goesOn = before && !bestEnds(before.text) && start - before.end <= 2;
  return bestEnds(text) && !goesOn && !/^[^\p{L}]*\p{Ll}/u.test(text);
}

// The words worth learning, the most useful first: [{lemma, word (as it is said there), at
// (its line), times, alone (the only new one in it)}]. stateOf(lemma): its state; floor: how
// frequent it has to be; carded: the ones with a card.
// Each word once, in the line that teaches it best: where it is the only new one, or one of
// two; whole, and neither short nor long. With three new words, the line teaches none.
function bestWords(segs, { stateOf, floor, carded = new Set(), limit = BEST_MAX }) {
  const words = new Map();
  segs.forEach((seg, i) => {
    const said = (seg.tokens || []).filter((x) => x.is_word && x.lemma);
    const fresh = said.filter((x) => stateOf(x.lemma) === "unknown");
    if (!fresh.length) return;
    const news = new Set(fresh.map((x) => x.lemma)).size;
    const cost = (news > 1 ? 2 : 0) + (bestWhole(segs, i) ? 0 : 1)
      + (said.length < BEST_SHORT || said.length > BEST_LONG ? 1 : 0);
    for (const x of fresh) {
      const w = words.get(x.lemma) || { times: 0, names: 0, zipf: 0, cost: Infinity };
      words.set(x.lemma, w);
      w.times++;
      w.zipf = Math.max(w.zipf, x.zipf || 0);
      if (x.pos === "PROPN") { w.names++; continue; }
      const alone = news === 1;
      if (news > 2 || cost > w.cost || (cost === w.cost && (w.alone || !alone))) continue;
      Object.assign(w, { cost, alone, at: i, word: x.t, pos: x.pos });
    }
  });
  const rows = [...words].filter(([lemma, w]) => w.at !== undefined && w.zipf >= floor && !carded.has(lemma)
    && w.names * 2 < w.times && w.pos !== "NUM" && !/\d/.test(w.word));
  // those of the grammar are the most frequent of all, and a card teaches little of them
  const last = (w) => (BEST_GRAMMAR.has(w.pos) ? 1 : 0);
  const use = (w) => w.zipf + BEST_AGAIN * Math.log2(w.times);
  rows.sort(([, a], [, b]) => last(a) - last(b) || use(b) - use(a) || a.at - b.at);
  return rows.slice(0, limit).map(([lemma, w]) => ({ lemma, word: w.word, at: w.at, times: w.times, alone: w.alone }));
}

if (typeof module !== "undefined" && module.exports) module.exports = { bestWords };
