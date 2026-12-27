// The dictation: what was written against what the line says, word by word. Arithmetic on
// text, no DOM.
//
// It forgives what isn't heard: capitals, punctuation, the kind of apostrophe, where the
// spaces go, and whether a number is in figures or in letters. A missing accent is almost
// right. The words are paired by edit distance, so that one missing doesn't fail the rest.
(function () {
  // ---------- numbers ----------
  // From 0 to 100, which is what comes up in a conversation. small: from 0 on, one after
  // the other ("/": also said that way). tens: from 20 on. and: between tens and ones.
  const NUMBERS = {
    es: { small: "cero uno/un/una dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno/veintiún/veintiuna veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve",
      tens: "veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa", and: "y", hundred: "cien" },
    ca: { small: "zero un/u/una dos/dues tres quatre cinc sis set vuit nou deu onze dotze tretze catorze quinze setze disset divuit dinou vint vintiun/vintiu/vintiuna vintidos/vintidues vintitres vintiquatre vinticinc vintisis vintiset vintivuit vintinou",
      tens: "vint trenta quaranta cinquanta seixanta setanta vuitanta noranta", hundred: "cent" },
    fr: { small: "zéro un/une deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dixsept dixhuit dixneuf",
      tens: "vingt trente quarante cinquante soixante", hundred: "cent" },
    en: { small: "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen",
      tens: "twenty thirty forty fifty sixty seventy eighty ninety", hundred: "hundred/onehundred/ahundred" },
    de: { small: "null eins/ein/eine/einen/einem/einer zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn",
      tens: "zwanzig dreissig vierzig fünfzig sechzig siebzig achtzig neunzig", hundred: "hundert/einhundert" },
    nl: { small: "nul een/één twee drie vier vijf zes zeven acht negen tien elf twaalf dertien veertien vijftien zestien zeventien achttien negentien",
      tens: "twintig dertig veertig vijftig zestig zeventig tachtig negentig", hundred: "honderd" },
    it: { small: "zero uno/un/una due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove",
      tens: "venti trenta quaranta cinquanta sessanta settanta ottanta novanta", hundred: "cento" },
    pt: { small: "zero um/uma dois/duas três quatro cinco seis sete oito nove dez onze doze treze catorze/quatorze quinze dezasseis/dezesseis dezassete/dezessete dezoito dezanove/dezenove",
      tens: "vinte trinta quarenta cinquenta sessenta setenta oitenta noventa", and: "e", hundred: "cem" },
    ru: { small: "ноль один/одна/одно два/две три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать",
      tens: "двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто", hundred: "сто" },
  };
  const HAN = "〇一二三四五六七八九";

  // 23 → ["veintitrés"], without the spaces it is written with. [] if there is no telling.
  function spell(n, lang) {
    if (n > 100) return [];
    if (/^(zh|yue|ja)$/.test(lang)) {
      if (!n || n === 100) return n ? ["百", "一百"] : ["零", "〇"];
      const ones = n % 10 ? HAN[n % 10] : "";
      return [n < 10 ? ones : (n < 20 ? "" : HAN[Math.floor(n / 10)]) + "十" + ones];
    }
    const d = NUMBERS[lang];
    if (!d) return [];
    if (n === 100) return d.hundred.split("/");
    const small = d.small.split(" "), of = (i) => small[i].split("/");
    if (n < small.length) return of(n);
    const ten = d.tens.split(" ")[Math.floor(n / 10) - 2], ones = n % 10;
    if (lang === "fr" && n >= 60) {              // it counts by twenties: 97 is 4 × 20 + 17
      const base = n >= 80 ? "quatrevingt" : "soixante", rest = n % 20;
      if (!rest) return n === 80 ? ["quatrevingts", base] : [base];
      return of(rest).map((o) => base + (n < 80 && rest % 10 === 1 ? "et" : "") + o);
    }
    if (!ones) return [ten];
    if (lang === "de") return [(ones === 1 ? "ein" : of(ones)[0]) + "und" + ten];
    if (lang === "nl") return of(ones).map((o) => o + (o.endsWith("e") ? "ën" : "en") + ten);
    if (lang === "it") return of(ones).map((o) => (/^[uo]/.test(o) ? ten.slice(0, -1) : ten) + (o === "tre" ? "tré" : o));
    return of(ones).map((o) => ten + (lang === "fr" && ones === 1 ? "et" : d.and || "") + o);
  }

  // ---------- its words ----------
  // What a line has and nobody says: notes for the deaf, music, and who speaks. In its
  // place go spaces, so that the rest stays where it was.
  const blank = (s) => " ".repeat(s.length);
  const said = (text) => text
    .replace(/\[[^\]]*\]|\([^)]*\)|（[^）]*）|［[^］]*］|【[^】]*】/g, blank)
    .replace(/(^|[\s\-–—])(\p{Lu}[\p{Lu}\p{N}.'’\- ]+:)(?=\s|$)/gu, (_all, before, who) => before + blank(who));

  // the same for the ear, or for the hand: ё and е, œ and oe, ß and ss
  const fold = (s) => s.normalize("NFKC").toLowerCase().replace(/ё/g, "е").replace(/œ/g, "oe").replace(/æ/g, "ae")
    .replace(/ß/g, "ss").replace(/[^\p{L}\p{M}\p{N}]/gu, "");
  // (what tells が from か is a mark too, but not an accent)
  const bare = (s) => s.normalize("NFD").replace(/(?![\u3099\u309A])\p{M}/gu, "");

  // Without spaces between words, each character is one. Elsewhere, a run of letters, with
  // the apostrophe inside; where it joins two words (l'home, qu'il) it also ends one.
  const HAN_KANA = "[\\p{Script=Han}\\p{Script=Hiragana}\\p{Script=Katakana}ー]";
  const LETTERS = `(?:(?!${HAN_KANA})[\\p{L}\\p{M}\\p{N}])+`;
  const JOINED = new RegExp(`${HAN_KANA}|${LETTERS}(?:['’ʼ\`´‘·]${LETTERS})*`, "gu");
  const APART = new RegExp(`${HAN_KANA}|${LETTERS}(?:·${LETTERS})*['’ʼ\`´‘]?`, "gu");
  const ELIDES = /^(fr|ca|it|pt)$/;

  // [{from, to, keys}]: where each one is in the text, and what it is compared by
  function words(text, lang) {
    return [...text.matchAll(ELIDES.test(lang) ? APART : JOINED)].map((m) => {
      const key = fold(m[0]);
      return { from: m.index, to: m.index + m[0].length,
               keys: /^\d{1,3}$/.test(key) ? [key, ...spell(+key, lang).map(fold)] : [key] };
    });
  }

  // ---------- one against the other ----------
  const MOST = 4;                  // words written as one, or one as several: quatre-vingt-dix-sept
  const LEFT_OUT = 0.7;            // so that a wrong word is a pair, and not one missing and one too many
  const ACCENT = 0.05;

  // each word, and joined to the ones after it
  function runs(list) {
    return list.map((w, i) => {
      const out = [];
      for (let n = 1, joined = ""; n <= MOST && i + n <= list.length; n++) {
        joined += list[i + n - 1].keys[0];
        const keys = n === 1 ? w.keys : [joined];
        out.push({ keys, bare: keys.map(bare) });
      }
      return out;
    });
  }
  const meet = (a, b) => a.some((x) => b.includes(x));

  function letters(a, b) {         // how many letters apart
    let row = Array.from({ length: b.length + 1 }, (_x, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const next = [i];
      for (let j = 1; j <= b.length; j++)
        next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      row = next;
    }
    return row[b.length];
  }
  const unlike = (a, b) => 0.6 + 0.4 * letters(a, b) / Math.max(a.length, b.length, 1);

  // compare(line, wrote, lang) → { words, wrote, right, near }
  //   words: those of the line, {from, to, state}: right, near (an accent), wrong, missing
  //   wrote: those that were written, the same: right, near, wrong, extra
  //   right: how many are; near: how many of them, but for an accent
  function compare(line, wrote, lang) {
    const a = words(said(line), lang), b = words(wrote, lang), n = a.length, m = b.length;
    const A = runs(a), B = runs(b), W = m + 1;
    const cost = new Float64Array((n + 1) * W).fill(Infinity), step = new Array((n + 1) * W);
    cost[0] = 0;
    const go = (i, j, p, q, c, state) => {
      const at = (i + p) * W + j + q, sum = cost[i * W + j] + c;
      if (sum < cost[at] - 1e-9) { cost[at] = sum; step[at] = [p, q, state]; }
    };
    for (let i = 0; i <= n; i++) for (let j = 0; j <= m; j++) {
      if (i < n && j < m) {
        for (let p = 1; p <= A[i].length; p++) for (let q = 1; q <= B[j].length; q++) {
          const x = A[i][p - 1], y = B[j][q - 1];
          if (meet(x.keys, y.keys)) go(i, j, p, q, 0, "right");
          else if (meet(x.bare, y.bare)) go(i, j, p, q, ACCENT * Math.max(p, q), "near");
          else if (p === 1 && q === 1) go(i, j, 1, 1, unlike(x.bare[0], y.bare[0]), "wrong");
        }
      }
      if (i < n) go(i, j, 1, 0, LEFT_OUT, "missing");
      if (j < m) go(i, j, 0, 1, LEFT_OUT, "extra");
    }
    const place = ({ from, to }) => ({ from, to, state: "" }), out = a.map(place), own = b.map(place);
    for (let i = n, j = m; i || j;) {
      const [p, q, state] = step[i * W + j];
      for (let k = 1; k <= p; k++) out[i - k].state = state;
      for (let k = 1; k <= q; k++) own[j - k].state = state;
      i -= p; j -= q;
    }
    const near = out.filter((w) => w.state === "near").length;
    return { words: out, wrote: own, near, right: near + out.filter((w) => w.state === "right").length };
  }

  // is there anything to write? Not in ♪, nor in [música]
  const spoken = (line) => /[\p{L}\p{N}]/u.test(said(line || ""));

  const Compare = { compare, spoken };
  if (typeof module !== "undefined" && module.exports) module.exports = Compare;
  if (typeof window !== "undefined") window.Compare = Compare;
})();
