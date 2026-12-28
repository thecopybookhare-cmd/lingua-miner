// The LinguaMiner extension on any page with a player: finds the subtitles of what is
// playing. Runs inside the page (MAIN world), in the frame that has the <video>, once
// the extension's icon is clicked: the page has usually loaded by then. On Netflix it
// is page-subs.js and on Disney+ page-disney-subs.js; content.js talks to the three
// the same way.
//
// It goes by how subtitles arrive, not by which player it is. The best first:
//   1. the files the player declares: <track>, video.js, JW Player
//   2. the lists of the film (HLS, DASH), among what the page has asked for
//   3. loose files the page has asked for, in any of the usual formats
//   4. the lines the browser already holds, if they cover the film
//   5. what there is of them, when nothing better can be read: the ones the browser
//      holds so far, or the ones a player draws on the page. It says that it is a part
// All of them come out as WebVTT. It only reads text, the same the page's player can
// read, and changes nothing in the page.
(() => {
  // with two copies installed, everything would be read twice (see content.js)
  const root = document.documentElement;
  if (root.hasAttribute("data-linguaminer-subs")) return;
  root.setAttribute("data-linguaminer-subs", "1");

  const AT_ONCE = 4;              // files at a time
  const TRIES = 3;
  const MAX_BYTES = 5e6;          // for a film, all in all
  const MAX_FILES = 3000;         // pieces of a track
  const MAX_LISTS = 12;
  const MAX_GUESS = 8;            // files that don't say their language
  const BEFORE = 120000;          // what is asked for this long before a film starts may be its own
  const WAIT = 6000;              // before saying there are none: some players add them late
  const parse = JSON.parse;
  const now = () => performance.now();
  // what won't get better by asking again
  const over = (why) => Object.assign(new Error(why), { over: true });
  const list = (x) => { try { return Array.from(x || []); } catch (e) { return []; } };

  // ---------- languages ----------
  const NAMED = "ca es fr en de pt it nl ru zh ja ko ar pl sv da no nb fi el tr uk ro cs hu he hi eu gl".split(" ");
  const nameOf = (where, type = "language") => new Intl.DisplayNames([where], { type, fallback: "none" });

  // "en", "en-US", "en_us", "eng" → "en"; "" if it isn't a language
  function code(text) {
    const m = /^([a-z]{2,3})(?![a-z])/i.exec(String(text || "").trim());
    const lang = m && new Intl.Locale(m[1]).language;
    return lang && !/^(?:und|mul|mis|zxx)$/.test(lang) && nameOf("en").of(lang) ? lang : "";
  }

  // "English", "Inglés (CC)", "anglais" → "en"
  let names = null;
  function named(label) {
    if (!names) {
      names = new Map();
      for (const where of NAMED.map((c) => nameOf(c)))
        for (const c of NAMED) names.set((where.of(c) || "").toLowerCase(), c);
    }
    if (/^[a-z]{2,3}(?:[-_][a-z\d]{2,4})?$/i.test(label)) return code(label);
    return label.toLowerCase().split(/[^\p{L}]+/u).map((w) => names.get(w)).find(Boolean) || "";
  }

  // "film.en.srt", "/es/1.vtt", "?lang=fr". Only a guess. `tlang` is what it is translated
  // to, and `hl`, usually, the language the page is in
  function inAddress(address) {
    const url = new URL(address, location.href);
    for (const by of [/^tlang$/i, /^(?:lang|language|locale|srclang)$/i, /^hl$/i])
      for (const [k, v] of url.searchParams) if (by.test(k) && code(v)) return code(v);
    const known = (w) => names.get(w.toLowerCase()) || (NAMED.includes(code(w)) ? code(w) : "");
    named("");
    const [file, ...folders] = url.pathname.split("/").reverse();
    const words = file.replace(/\.\w+$/, "").split(/[^a-z]+/i).filter((w) => w && !/^(?:cc|sdh|hi|forced|default|auto|captions?|subs?|subtitles?)$/i.test(w));
    const [last = "", before = ""] = words.reverse();
    // «pt-br»: the last one is the country
    if (last.length === 2 && NAMED.includes(before.toLowerCase()) && nameOf("en", "region").of(last.toUpperCase())
      && (!known(last) || new Intl.Locale(before).maximize().region === last.toUpperCase())) return known(before);
    return known(last) || folders.map((f) => (/^[a-z]{2,3}(?:[-_][a-z]{2})?$|^[a-z]{5,}$/i.test(f) ? known(f) : "")).find(Boolean) || "";
  }

  // The commonest words of each one that the others don't have: a file that doesn't
  // say its language says it with them.
  const WORDS = Object.fromEntries(Object.entries({
    ca: "amb els les i per què això una molt són aquest tot ho jo també però meu ara més tinc no és el la de que hi ets estic aquí vols",
    es: "con los las y por qué esto una muy son este todo lo yo también pero mi ahora más tengo no es el la de que está estoy aquí quieres",
    fr: "je ne pas les des est et une vous dans pour c'est il mais avec tout sur nous qui ce que le la de tu moi elle",
    en: "the and you to of is that it what i'm for this not have are with be don't it's i a he she was we",
    de: "und ich nicht das die ist der sie ein zu es wir mit was den auf du er mir hier",
    pt: "com os as e por isso uma muito são este tudo eu também mas meu agora mais você em do da não é o a de que está aqui",
    it: "con gli le e per questo una molto sono tutto io anche ma mio ora più di il ho che non è la un cosa sei qui",
    nl: "het een en van ik je niet dat is de wat we zijn voor met maar dit hij ze hier",
  }).map(([lang, words]) => [lang, new Set(words.split(" "))]));
  // and the ones that have their own letters, with them
  const LETTERS = [["ja", /[\p{Script=Hiragana}\p{Script=Katakana}]/gu, 0.1], ["ko", /\p{Script=Hangul}/gu, 0.5], ["zh", /\p{Script=Han}/gu, 0.5],
                   ["uk", /[іїєґ]/g, 0.03], ["ru", /[ыэё]/g, 0.005]];
  function heard(cues) {
    const text = cues.slice(0, 400).map((c) => c.text).join(" ").slice(0, 20000).toLowerCase().replace(/’/g, "'");
    const some = (re) => (text.match(re) || []).length, letters = some(/\p{L}/gu);
    const own = LETTERS.find(([, re, share]) => some(re) > letters * share);
    if (own) return own[0];
    const words = text.match(/[\p{L}·']+/gu) || [];
    const [a, b] = Object.entries(WORDS).map(([lang, set]) => [words.filter((w) => set.has(w)).length, lang])
      .sort((x, y) => y[0] - x[0]);
    return a[0] >= 5 && a[0] > words.length * 0.15 && a[0] > b[0] * 1.2 ? a[1] : "";
  }

  // ---------- lines ----------
  const TIME = /(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2}(?:[.,]\d{1,6})?)/.source;
  const ARROW = new RegExp(`^\\s{0,9}${TIME}\\s{0,9}-->\\s{0,9}${TIME}`);
  const secs = (h, m, s) => (h || 0) * 3600 + m * 60 + Number(s.replace(",", "."));

  const clock = new RegExp(`^${TIME}$`);
  const SBV = new RegExp(`^${TIME},${TIME}$`);
  // without what is between two marks: «{\an8}Come in» → «Come in»
  const without = (text, from, to) => text.split(from)
    .map((p, i) => (i && p.includes(to) ? p.slice(p.indexOf(to) + to.length) : (i ? from : "") + p)).join("");

  // WebVTT, SubRip and SBV
  function plain(text) {
    const cues = [];
    let cue = null;
    for (const line of text.split(/\r\n?|\n/)) {
      const m = line.includes("-->") ? ARROW.exec(line.slice(0, 200)) : line.length < 60 && SBV.exec(line.trim());
      if (m) cues.push(cue = { start: secs(m[1], m[2], m[3]), end: secs(m[4], m[5], m[6]), text: "" });
      else if (!line.trim()) cue = null;
      else if (cue) cue.text += (cue.text && "\n") + without(line, "{\\", "}");
    }
    return cues;
  }

  // SubStation Alpha: what is said, without the drawings and the karaoke
  function ass(text) {
    let fields = "layer,start,end,style,name,marginl,marginr,marginv,effect,text".split(",");
    const cues = [];
    for (const line of text.split(/\r\n?|\n/)) {
      if (/^format:.{0,300},\s{0,9}text\s{0,9}$/i.test(line)) fields = line.slice(7).toLowerCase().split(",").map((f) => f.trim());
      if (!/^dialogue:/i.test(line)) continue;
      const values = line.slice(9).split(",");
      const get = (name) => (values[fields.indexOf(name)] || "").trim();
      const said = values.slice(fields.length - 1).join(",");
      const [a, b] = [clock.exec(get("start")), clock.exec(get("end"))];
      if (!a || !b || /\\p[1-9]/.test(said) || /^(?:fx|karaoke)/i.test(get("effect"))) continue;
      cues.push({ start: secs(a[1], a[2], a[3]), end: secs(b[1], b[2], b[3]),
                  text: without(said, "{", "}").replace(/\\n/gi, "\n").replace(/\\h/g, " ") });
    }
    return cues;
  }

  // An XML as a tree. By hand: where a page asks for Trusted Types, a script can't use
  // DOMParser. A name goes without its prefix: «tt:p» is «p».
  const local = (name) => name.slice(name.lastIndexOf(":") + 1);
  function xml(text) {
    const top = { tag: "", at: {}, kids: [] }, inside = [top];
    for (let i = 0; i < text.length;) {
      const el = inside[inside.length - 1], from = text.indexOf("<", i);
      el.kids.push(text.slice(i, from < 0 ? undefined : from));
      if (from < 0) break;
      const skip = [["<!--", "-->"], ["<![CDATA[", "]]>"], ["<?", "?>"]].find(([a]) => text.startsWith(a, from));
      const to = skip ? text.indexOf(skip[1], from) : closing(text, from);
      if (to < 0) throw over("broken");
      i = to + (skip ? skip[1].length : 1);
      if (skip) { if (skip[1] === "]]>") el.kids.push(text.slice(from + 9, to)); continue; }
      const tag = text.slice(from + 1, to);
      if (tag[0] === "!") continue;
      if (tag[0] === "/") { if (inside.length > 1) inside.pop(); continue; }
      const at = {};
      for (const m of tag.matchAll(/([^\s=\/"']{1,60})\s{0,9}=\s{0,9}(?:"([^"]*)"|'([^']*)')/g)) at[local(m[1])] = entities(m[2] ?? m[3]);
      const kid = { tag: local(tag.split(/[\s\/]/, 1)[0]), at, kids: [] };
      el.kids.push(kid);
      if (!tag.endsWith("/")) inside.push(kid);
    }
    return top;
  }
  function closing(text, i) {                // the «>» of a tag, not one inside a value
    let quote = "";
    for (; i < text.length; i++) {
      const c = text[i];
      if (quote) { if (c === quote) quote = ""; }
      else if (c === '"' || c === "'") quote = c;
      else if (c === ">") return i;
    }
    return -1;
  }
  const entities = (text) => text.replace(/&(amp|lt|gt|quot|apos);/g, (_, n) => ({ amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" })[n]);
  function every(el, tag) {                  // the ones inside, in order
    const found = [], left = [el];
    for (let x; (x = left.pop());) {
      if (x.tag === tag) found.push(x);
      left.push(...x.kids.filter((k) => k.kids).reverse());
    }
    return found;
  }

  // TTML (dfxp, imsc). The times as parse_ttml in app/subs.py reads them
  function ttml(text) {
    const tt = xml(text).kids.find((k) => k.tag === "tt");
    if (!tt) throw over("not a TTML");
    const fps = Number(tt.at.frameRate) || 30, tick = Number(tt.at.tickRate) || fps;
    const unit = { h: 3600, m: 60, s: 1, ms: 0.001, f: 1 / fps, t: 1 / tick };
    const time = (value) => {
      let m = /^(\d{1,3}):(\d\d?):(\d\d?)(?:([.:])(\d{1,9}))?$/.exec(value);
      if (m) return m[1] * 3600 + m[2] * 60 + Number(m[3]) + (m[4] === ":" ? m[5] / fps : Number(`0.${m[5] || 0}`));
      m = /^(\d{1,15}(?:\.\d{1,9})?)(h|ms|m|s|f|t)$/.exec(value);
      return m ? m[1] * unit[m[2]] : NaN;
    };
    // the reading over the Japanese characters would say each word twice
    const small = new Set(every(tt, "style").filter((x) => /^text/.test(x.at.ruby)).map((x) => x.at.id));
    const words = (el) => (typeof el === "string" ? el.replace(/\s+/g, " ") : el.tag === "br" ? "\n"
      : /^text/.test(el.at.ruby) || (el.at.style || "").split(" ").some((x) => small.has(x)) ? "" : el.kids.map(words).join(""));
    const lines = new Map();                 // two that speak at once are one line
    for (const p of every(tt, "p")) {
      const start = time(p.at.begin), end = p.at.end ? time(p.at.end) : start + time(p.at.dur);
      const said = words(p).trim();
      if (!said) continue;
      const cue = lines.get(`${start}/${end}`);
      if (cue) cue.text += `\n${said}`; else lines.set(`${start}/${end}`, { start, end, text: said });
    }
    if (!lines.size && every(tt, "image").length + every(tt, "div").filter((x) => x.at.backgroundImage).length) throw Object.assign(over("pictures"), { pictures: true });
    return [...lines.values()];
  }

  // the objects of a JSON, in order; `visit` says true at the ones there is no need to look into
  function walk(value, visit) {
    const left = [value];
    for (let n = 0; left.length && n < 500000; n++) {
      const x = left.pop();
      if (!x || typeof x !== "object" || (!Array.isArray(x) && visit(x))) continue;
      const kids = Object.values(x);
      for (let i = kids.length - 1; i >= 0; i--) left.push(kids[i]);
    }
  }
  // It may be a list of files, each with its language (PeerTube, Brightcove), or what a
  // service answers, with the format apart: «…/id/12?format=srt»
  const FORMAT = "(?:vtt|webvtt|srt|ass|ssa|sbv|ttml2?|dfxp)(?![a-z\\d])";
  const IN_FORMAT = new RegExp(`\\.${FORMAT}|[?&](?:format|fmt|type|ext|extension|output)=${FORMAT}`, "i");
  // Next to the address may go the name the file had («fileName»), which leads nowhere: it
  // says that the address is of subtitles, when this one doesn't
  const ITS_NAME = /name$|^(?:title|label|release|display|media)$/i;
  const ITS_ADDRESS = /^(?:(?:file|download|sub(?:title)?s?)[-_]?)?(?:url|uri|src|href|link|file|path|download)$/i;
  const IS_FORMAT = new RegExp(`^${FORMAT}$|${IN_FORMAT.source}`, "i");
  function addressIn(x) {
    const all = Object.entries(x).filter(([, v]) => typeof v === "string" && v.length < 4000);
    const may = all.filter(([, v]) => /^(?:https?:|[^\s:]*$)/i.test(v)), said = may.filter(([, v]) => IN_FORMAT.test(v));
    return (said.find(([k]) => !ITS_NAME.test(k)) || (all.some(([, v]) => IS_FORMAT.test(v))
      && may.find(([k, v]) => ITS_ADDRESS.test(k) && /^(?:https?:)?\/./i.test(v))) || said[0] || [])[1];
  }
  function filesSaid(text, base) {
    const found = [];
    walk(parse(text), (x) => {
      const url = addressIn(x);
      if (!url) return false;
      const by = (...keys) => keys.map((k) => x[k]).find(Boolean), lang = by("srclang", "language", "lang", "languageCode", "locale", "code");
      found.push({ url: new URL(url, base).href, lang: (lang && lang.id) || lang, label: by("label", "name", "title", "display") || (lang && lang.label), kind: x.kind });
      return true;
    });
    return found.slice(0, 200);
  }

  // A list of lines in a JSON, wherever it is and whatever its names are
  const KEYS = Object.entries({
    start: "start starttime startms startseconds startoffset tstartms from begin begintime offset offsetms time timems timestamp t",
    end: "end endtime endms endseconds endoffset to until stop",
    dur: "dur duration durationms durationseconds ddurationms length d",
    text: "text content caption subtitle line sentence value utf8 body transcript segs",
  }).map(([what, all]) => [what, new Set(all.split(" "))]);
  const json = (text, dur) => rowsIn(parse(text), dur);
  function rowsIn(what, dur) {
    const value = (v) => {
      const m = typeof v === "string" && clock.exec(v.trim());
      return m ? secs(m[1], m[2], m[3]) : typeof v === "number" || (typeof v === "string" && v.trim()) ? Number(v) : NaN;
    };
    const rows = [];
    let ms = false;
    walk(what, (x) => {
      const row = {};
      for (const k of Object.keys(x).slice(0, 40))
        for (const [what, all] of KEYS)
          if (row[what] === undefined && all.has(k.toLowerCase().replace(/[^a-z\d]/g, ""))) { row[what] = x[k]; ms = ms || /ms$/i.test(k); }
      const said = Array.isArray(row.text) ? row.text.map((p) => (typeof p === "string" ? `${p}\n` : (p && p.utf8) || "")).join("") : row.text;
      const start = value(row.start);
      if (typeof said !== "string" || !(start >= 0)) return false;
      rows.push({ start, end: row.end !== undefined ? value(row.end) : start + value(row.dur), text: said });
      return true;
    });
    // several languages in one file: there is no telling which is which
    if (rows.some((r, i) => i && r.start < rows[i - 1].start - 60)) return [];
    const scale = ms || (rows.length && rows[rows.length - 1].start > dur * 1.1 + 60) ? 0.001 : 1;
    return rows.map((r, i) => ({ text: r.text, start: r.start * scale,
      end: (r.end >= r.start ? r.end : Math.min(rows[i + 1] ? rows[i + 1].start : Infinity, r.start + 6 / scale)) * scale }));
  }

  // Or all the languages in one file, each with its lines: under its name, or next to it
  function tongues(text, base) {
    const found = [], ours = parse(text);
    const add = (lang, label, what) => {
      if (!code(lang) || found.length >= 100 || !rowsIn(what, Infinity).length) return false;
      const url = `${base}#${found.length}`;
      found.push({ url, lang, label, from: { doubt: true }, files: [{ url, text: JSON.stringify(what), at: 0, from: 0, len: Infinity }] });
      return true;
    };
    walk(ours, (x) => {
      const named = Object.keys(x).filter((k) => x[k] && typeof x[k] === "object" && /^[a-z]{2,3}(?:[-_][a-z\d]{2,4})?$/i.test(k) && code(k));
      if (named.length > 1 && named.filter((k) => add(k, "", x[k])).length) return true;
      const lang = ["srclang", "language", "lang", "languageCode", "locale"].map((k) => x[k]).find((v) => typeof v === "string" && v);
      return !!lang && Object.values(x).some((v) => v && typeof v === "object") && add(lang, x.label || x.name || x.title, x);
    });
    return found;
  }

  // by what is inside: neither the name nor what the server says can be trusted
  function linesIn(text, dur) {
    const head = text.slice(0, 5000).trimStart();
    if (/^\[(?:script info|v4|events)|^dialogue:/im.test(head)) return ass(text);
    if (/^[[{]/.test(head)) return json(text, dur);
    return head[0] === "<" ? ttml(text) : plain(text);
  }

  // ---------- text inside mp4 files ----------
  // DASH and HLS may cut a track in mp4 files (ISO 14496-30): each sample is a TTML
  // (stpp), or the lines of a moment in little boxes (wvtt).
  const nameOfAtom = (b, at) => String.fromCharCode(...b.subarray(at, at + 4));
  const isMp4 = (b) => /^(?:ftyp|styp|sidx|moof|moov|emsg|prft|free)$/.test(nameOfAtom(b, 4));
  function atoms(b, from = 0, to = b.length) {
    const v = new DataView(b.buffer, b.byteOffset, b.length), all = [];
    for (let at = from; at < to;) {
      if (at + 8 > to || all.length > 20000) throw over("a bad mp4");
      let size = v.getUint32(at), head = 8;
      if (size === 1 && at + 16 <= to) { size = Number(v.getBigUint64(at + 8)); head = 16; }
      if (size === 0) size = to - at;
      if (size < head || at + size > to) throw over("a bad mp4");
      all.push({ name: nameOfAtom(b, at + 4), at, from: at + head, to: at + size });
      at += size;
    }
    return all;
  }
  const inside = (b, x, ...names) => names.reduce((now, name) => now.flatMap((y) => atoms(b, y.from, y.to)).filter((y) => y.name === name), [x]);

  // where each sample is and when, in units of its scale
  function samplesOf(b, top) {
    const v = new DataView(b.buffer, b.byteOffset, b.length), all = [];
    const long = (at) => Number(v.getBigUint64(at));
    for (const moof of top.filter((x) => x.name === "moof")) for (const traf of inside(b, moof, "traf")) {
      const kids = atoms(b, traf.from, traf.to), [head] = kids.filter((x) => x.name === "tfhd"), [when] = kids.filter((x) => x.name === "tfdt");
      if (!head) throw over("a bad mp4");
      const flags = v.getUint32(head.from);
      let at = head.from + 8;
      const some = (bit, size, read) => { if (!(flags & bit)) return undefined; at += size; return read(at - size); };
      const base = some(1, 8, long) ?? moof.at;
      some(2, 4, () => 0);
      const dur = some(8, 4, (x) => v.getUint32(x)), len = some(16, 4, (x) => v.getUint32(x));
      let time = !when ? 0 : v.getUint8(when.from) ? long(when.from + 4) : v.getUint32(when.from + 4), end = moof.to + 8;
      for (const run of kids.filter((x) => x.name === "trun")) {
        const has = v.getUint32(run.from), n = v.getUint32(run.from + 4);
        let p = run.from + 8;
        const next = (bit, or) => (has & bit ? v.getUint32((p += 4) - 4) : or);
        if (has & 1) end = base + v.getInt32((p += 4) - 4);
        next(4);
        for (let i = 0; i < n; i++) {
          const d = next(0x100, dur), size = next(0x200, len);
          next(0x400);
          next(0x800);
          if (d === undefined || size === undefined || end < 0 || end + size > b.length || all.length > 100000) throw over("a bad mp4");
          all.push({ time, dur: d, data: b.subarray(end, end += size) });
          time += d;
        }
      }
    }
    return all;
  }

  // The lines of one file. A piece doesn't say its scale (the head of the track does,
  // which is another file), but it is known how long it lasts: its times come out
  // counted from its start, and onTime() sees it.
  function inMp4(b, len, dur) {
    const top = atoms(b), all = samplesOf(b, top), utf8 = new TextDecoder(), cues = [];
    if (!all.length && top.some((x) => x.name === "mdat" && x.to > x.from)) throw over("a bad mp4");
    const [head] = top.filter((x) => x.name === "moov").flatMap((x) => inside(b, x, "trak", "mdia", "mdhd"));
    const v = new DataView(b.buffer, b.byteOffset, b.length), scale = head && v.getUint32(head.from + (v.getUint8(head.from) ? 20 : 12));
    const sum = all.reduce((n, x) => n + x.dur, 0), zero = scale ? 0 : (all[0] || {}).time, unit = scale ? 1 / scale : len / sum;
    for (const { time, dur: d, data } of all) {
      if (!data.length) continue;
      const start = data[0] === 0xEF ? 3 : 0;                      // the mark of the UTF-8
      if (data[start] === 0x3C) { cues.push(...linesIn(utf8.decode(data), dur)); continue; }
      for (const box of atoms(data)) {
        if (!/^vtt[cexa]$/.test(box.name)) throw over("not text");
        const text = box.name === "vttc" ? inside(data, box, "payl").map((x) => utf8.decode(data.subarray(x.from, x.to))).join("\n") : "";
        if (text && !Number.isFinite(unit)) throw over("times");
        if (text) cues.push({ start: (time - zero) * unit, end: (time - zero + d) * unit, text });
      }
    }
    return cues;
  }

  // the note of an HLS piece: which moment of the film its own time LOCAL is
  function mapOf(text) {
    const line = (/^X-TIMESTAMP-MAP=.{0,200}/m.exec(text.slice(0, 2000)) || [""])[0];
    const film = /MPEGTS:(\d{1,12})/.exec(line), own = /LOCAL:([\d:.]{1,20})/.exec(line), m = own && clock.exec(own[1]);
    return film && m ? { film: film[1] / 90000, own: secs(m[1], m[2], m[3]) } : null;
  }

  // Many files, one time: they may count from the start of the film, from their own,
  // from the one of their part (an advert cuts it), as their note says, or by the clock
  // of the recording, that DASH lists tell. It is
  // the way in which the lines fall inside their pieces.
  function onTime(files) {
    const first = files.find((f) => f.map);
    const ways = [() => 0, (f) => f.at, (f) => f.from,
                  (f) => (f.map ? f.map.film - first.map.film + first.at - f.map.own : 0),
                  (f) => (f.own === undefined ? 0 : f.at - f.own)];
    const right = (way) => files.reduce((n, f) => n
      + f.cues.filter((c) => c.end + way(f) > f.at - 2 && c.start + way(f) < f.at + f.len + 2).length, 0);
    const [n, way] = ways.map((w) => [right(w), w]).reduce((a, b) => (b[0] > a[0] ? b : a));
    if (n < files.reduce((m, f) => m + f.cues.length, 0) * 0.8) throw over("times");
    return files.flatMap((f) => f.cues.map((c) => ({ ...c, start: c.start + way(f), end: c.end + way(f) })));
  }

  // In order, and once: a line on both sides of a cut comes in the two pieces, and an
  // animated one comes once per frame.
  function tidy(cues) {
    const last = new Map(), out = [];
    for (const c of cues.filter((x) => x.text.trim() && x.end >= x.start).sort((a, b) => a.start - b.start)) {
      const before = last.get(c.text);
      if (before && c.start - before.end < 0.1) before.end = Math.max(before.end, c.end);
      else { out.push(c); last.set(c.text, c); }
    }
    return out;
  }
  const stamp = (t) => new Date(Math.max(0, Math.round(t * 1000))).toISOString().slice(11, 23);
  const vtt = (cues) => `WEBVTT\n\n${cues.map((c) => `${stamp(c.start)} --> ${stamp(c.end)}\n`
    + `${c.text.split(/\r\n?|\n/).filter((l) => l.trim()).join("\n")}\n`).join("\n")}`;

  // The pictures of the time bar, the chapters and other data come in the same files.
  // What a track says it is doesn't tell: Fluid Player's subtitles say «metadata»
  // (seen on 25 Dec 2026).
  function isTalk(cues) {
    const data = /#xywh=|^\s{0,9}\[?\{\s{0,9}"|\.(?:jpe?g|png|webp|gif|avif)\s{0,9}(?:[?#]|$)/i;
    const odd = cues.filter((c) => c.end - c.start > 25 || data.test(c.text.slice(0, 500)));
    return cues.length > 0 && odd.length * 2 < cues.length;
  }

  // Players that load as they go hold the next minutes and what was seen before. The
  // whole film leaves no long gap: neither at the start, nor in the middle, nor at the end.
  function whole(cues, dur) {
    const most = Math.min(480, Math.max(60, dur / 4));
    let at = 0;
    for (const c of cues) {
      if (c.start - at > most) return false;
      at = Math.max(at, c.end);
    }
    return dur - at <= most;
  }

  // ---------- reading ----------
  let open = 0;
  const queue = [];
  // like the page asks: the second time with its session, for a file on another host
  // mp4: its list says that the text is inside mp4 files, and servers call those a video
  async function get(url, film, tries, mp4) {
    mine.add(new URL(url, location.href).href);
    if (open >= AT_ONCE) await new Promise((ok) => queue.push(ok)); else open++;
    try {
      const r = await fetch(url, { credentials: tries === 2 ? "include" : "same-origin", signal: AbortSignal.timeout(20000) });
      if (!r.ok) throw new Error(r.status);
      const type = r.headers.get("content-type") || "";
      if (!mp4 && /^(?:video|audio|image|font)\//i.test(type) && !/mpegurl/i.test(type)) throw over("not text");
      const parts = [], reader = r.body.getReader();
      for (let p; !(p = await reader.read()).done;) {
        film.left -= p.value.length;
        if (film.left < 0) { reader.cancel().catch(() => {}); throw over("too much"); }
        parts.push(p.value);
      }
      const bytes = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
      parts.reduce((at, p) => { bytes.set(p, at); return at + p.length; }, 0);
      return mp4 && isMp4(bytes) ? { bytes, url: r.url || url } : { text: decode(bytes, type), url: r.url || url };
    } finally {
      const next = queue.shift();
      if (next) next(); else open--;
    }
  }

  // UTF-8, or what the server says, or the one of the old .srt files
  function decode(bytes, type) {
    const charset = (/charset=["']?([\w-]+)/i.exec(type) || [])[1];
    const wide = { "255,254": "utf-16le", "254,255": "utf-16be" }[bytes.slice(0, 2).join()];
    for (const name of [wide || "utf-8", charset])
      try { return new TextDecoder(name, { fatal: true }).decode(bytes); } catch (e) { /* the next one */ }
    return new TextDecoder("windows-1252").decode(bytes);
  }

  // up to three times, with no hurry to ask again
  const gaveUp = (x) => !x.done && !x.busy && x.tries >= (x.loose ? 2 : TRIES);
  function attempt(x, job) {
    if (x.done || x.busy || gaveUp(x) || now() < x.again) return;
    x.busy = true;
    x.tries++;
    job(x).then(() => { x.done = true; }, (e) => { x.again = now() + 2000; if (e.over) x.tries = TRIES; })
      .then(() => { x.busy = false; look(); });
  }

  async function readTrack(film, t) {
    if (!t.files) {
      if (!t.list) t.files = [{ url: t.url, at: 0, from: 0, len: Infinity }];
      else { const { text, url } = await get(t.url, film, t.tries); t.files = ofFilm(t.from, piecesIn(text, url)); }
    }
    // the ones of what is being watched go first
    const left = t.files.filter((f) => f.text === undefined), here = film.v.currentTime || 0;
    left.push(...left.splice(0, Math.max(0, left.findIndex((f) => f.at + f.len > here - 10))));
    t.began = t.began || now();
    let failed = null, fails = 0;
    await Promise.all(Array.from({ length: AT_ONCE }, async () => {
      for (let f; fails < 3 && (f = left.shift());)
        try {
          const { text = "", bytes } = await get(f.url, film, t.tries, f.mp4);
          if (bytes) { f.text = ""; f.cues = inMp4(bytes, f.len, film.dur); continue; }
          // an error page in the place of a piece would be a hole nobody notices
          if (t.files.length > 1 && !/^\s*(?:$|WEBVTT|<(?!!doctype|html))/i.test(text.slice(0, 1000))) throw new Error("not a piece");
          f.text = text;
        } catch (e) { failed = e; fails += e.over ? 3 : 1; }
    }));
    if (failed && t.el) return settle(film, t, await byBrowser(t.el));
    if (failed) throw failed;
    const first = t.files[0].text;
    if (t.loose && isList(first)) { asked.get(t.url).list = t.not = true; return; }
    if (t.loose && /^\s*[[{]/.test(first)) try { film.said.push(...filesSaid(first, t.url), ...tongues(first, t.url)); } catch (e) { /* it isn't a JSON */ }
    if (t.files.length === 1) t.files[0].len = Infinity;           // whatever its list says, it is all there
    let cues = [];
    try {
      cues = onTime(t.files.map((f) => ({ ...f, map: mapOf(f.text), cues: f.cues || linesIn(f.text, film.dur) })));
    } catch (e) {
      t.pictures = !!e.pictures;
      if (!t.loose || t.pictures) throw over(e.message);
    }
    t.files = [];
    settle(film, t, cues);
  }

  // Two hours in pieces are hundreds of files: meanwhile, the lines there are so far
  function soFar(film, t, lang) {
    const last = film.part[lang];
    if (t.loose || !t.files || (t.from && t.from.doubt) || !(now() - (last ? last.at : t.began) > 5000)) return null;
    let cues = [];
    try {
      const read = t.files.filter((f) => f.text !== undefined);
      for (const f of read) f.cues = f.cues || linesIn(f.text, film.dur);
      cues = tidy(onTime(read.map((f) => ({ ...f, map: mapOf(f.text) }))));
    } catch (e) {
      return null;                                                 // at the end it will be known what is wrong
    }
    if (!isTalk(cues) || (last && cues.length <= last.many) || (t.guess && heard(cues) !== lang)) return null;
    return film.part[lang] = { n: `part${cues.length}`, many: cues.length, at: now(), label: t.label || t.lang, text: vtt(cues), partial: "reading" };
  }

  // The browser may load a file the page may not read: it is put on for a moment,
  // hidden, and then goes back to how it was.
  async function byBrowser(el) {
    const back = lend(el.track);
    try {
      for (let i = 0; i < 20 && el.readyState < 2; i++) await new Promise((ok) => setTimeout(ok, 250));
      if (el.readyState !== 2) throw new Error("not loaded");
      return held(el.track);
    } finally {
      back();
    }
  }
  function lend(text) {
    if (text.mode !== "disabled" || theirs.has(text)) return () => {};
    text.mode = "hidden";
    return () => { if (text.mode === "hidden") text.mode = "disabled"; };      // unless someone turned it on
  }
  const held = (text) => list(text.cues).slice(0, 20000).filter((c) => typeof c.text === "string")
    .map((c) => ({ start: c.startTime, end: c.endTime, text: c.text || inDrawing(c) }));
  // dash.js leaves the text of a cue empty when it draws it itself (a TTML inside mp4
  // files, captions inside the picture): what it says is in its elements, or in the tree
  // they will be made of (an ISD, from imsc.js)
  function inDrawing(c) {
    let left = 500;
    const words = (x) => {
      if (!x || left-- <= 0) return "";
      if (typeof x.data === "string" || typeof x.text === "string") return String(x.data || x.text).replace(/\s+/g, " ");
      const kind = String(x.localName || x.kind || "");
      return kind === "br" ? "\n" : list(x.childNodes || x.contents).map(words).join("") + (/^(?:p|div)$/.test(kind) ? "\n" : "");
    };
    try {
      return words(c.cueHTMLElement || c.isd).replace(/ ?\n\s*/g, "\n").trim();
    } catch (e) {
      return "";
    }
  }

  // what was read, if it really is the subtitles of this film
  function settle(film, t, cues) {
    cues = tidy(cues);
    if (!cues.length && !t.loose) throw over("empty");
    // a loose file may be of another film
    const doubt = t.loose || (t.from && t.from.doubt);
    if (!isTalk(cues) || (doubt && cues[cues.length - 1].start > film.dur + 10)) { t.not = true; return; }
    if (t.guess) t.lang = heard(cues) || t.lang;
    // or one of the pieces of this one
    if (doubt && !whole(cues, film.dur) && (doubt.length > 2 || cues[cues.length - 1].end < film.dur / 2)) {
      for (const x of t.loose || [t]) x.part = true;
      return;
    }
    t.text = vtt(cues);
  }

  // ---------- lists: HLS ----------
  const isList = (text) => /^\s*#EXTM3U|<MPD[\s>]/i.test(text.slice(0, 3000));

  // the ones of a main list, and the lists it speaks of: there is nothing to look for there
  function hls(text, base) {
    const tracks = [], inside = [];
    if (!/^#EXT-X-(?:STREAM-INF|MEDIA):/m.test(text)) {
      if (/^[^#\s][^\s]{0,2000}\.(?:web)?vtt(?:[?#]|\s|$)/m.test(text)) tracks.push({ url: base, list: true });
      return { tracks, inside };
    }
    for (const line of text.split(/\r?\n/)) {
      if (line && line[0] !== "#") inside.push(new URL(line.trim(), base).href);
      if (!line.startsWith("#EXT-X-MEDIA:")) continue;
      const a = Object.fromEntries([...line.matchAll(/([A-Z\d-]{1,40})=(?:"([^"]*)"|([^,]*))/g)].map((m) => [m[1], m[2] ?? m[3]]));
      if (!a.URI) continue;
      const url = new URL(a.URI, base).href;
      inside.push(url);
      if (a.TYPE === "SUBTITLES") tracks.push({ url, list: true, lang: a.LANGUAGE, label: a.NAME, forced: a.FORCED === "YES",
        cc: /describes-music-and-sound/.test(a.CHARACTERISTICS) });
    }
    return { tracks, inside };
  }

  // the files of a track: {url, at, len, from}, where it falls and where its part starts
  function piecesIn(text, base) {
    const files = [];
    let at = 0, from = 0, len = 0, mp4;
    if (!/^#EXT-X-(?:ENDLIST|PLAYLIST-TYPE:VOD)/m.test(text)) throw over("live");       // still being written
    for (const line of text.split(/\r?\n/).map((l) => l.trim())) {
      if (/^#EXT-X-KEY:(?!METHOD=NONE)/.test(line)) throw over("not text");
      if (line.startsWith("#EXT-X-MAP:")) mp4 = true;
      if (line === "#EXT-X-DISCONTINUITY") from = at;
      else if (line.startsWith("#EXTINF:")) len = parseFloat(line.slice(8)) || 0;
      else if (line && line[0] !== "#") {
        const url = new URL(line, base).href, last = files[files.length - 1];
        if (last && last.url === url) last.len += len;             // one file, cut by bytes
        else files.push({ url, at, from, len, mp4 });
        at += len;
        if (files.length > MAX_FILES) throw over("too many");
      }
    }
    return files;
  }
  const partsOf = (files) => files.reduce((m, f) => m.set(f.from, (m.get(f.from) || 0) + f.len), new Map());
  const longest = (files) => [...partsOf(files)].reduce((a, b) => (b[1] > a[1] ? b : a), [0, 0]);
  // A player that doesn't count the logo in front or the adverts counts the longest part
  const ofFilm = (l, files) => (l.alone ? files.filter((f) => f.from === longest(files)[0]).map((f) => ({ ...f, at: f.at - f.from, from: 0 })) : files);

  // ---------- lists: DASH ----------
  const kidsOf = (el, tag) => el.kids.filter((k) => k.tag === tag);
  const iso = (text) => {
    const m = /^P(?:(\d{1,3})D)?T?(?:(\d{1,4})H)?(?:(\d{1,6})M)?(?:(\d{1,9}(?:\.\d{1,9})?)S)?$/.exec(text || "");
    return m ? (m[1] || 0) * 86400 + (m[2] || 0) * 3600 + (m[3] || 0) * 60 + Number(m[4] || 0) : NaN;
  };
  function dash(text, base) {
    const mpd = every(xml(text), "MPD")[0], all = iso(mpd.at.mediaPresentationDuration), tracks = new Map();
    let end = 0;
    for (const period of kidsOf(mpd, "Period")) {
      const start = period.at.start ? iso(period.at.start) : end;
      const dur = period.at.duration ? iso(period.at.duration) : all - start;
      end = start + dur;
      for (const set of kidsOf(period, "AdaptationSet")) {
        const rep = kidsOf(set, "Representation")[0];
        const kind = rep && [set.at.contentType, set.at.mimeType, rep.at.mimeType, set.at.codecs, rep.at.codecs].join(" ");
        if (!rep || !/\btext\b|ttml|vtt|stpp|subrip/i.test(kind)) continue;
        const roles = kidsOf(set, "Role").concat(kidsOf(set, "Accessibility")).map((r) => r.at.value).join(" ");
        const label = set.at.label || kidsOf(set, "Label").map((l) => l.kids.join("")).join(" ");
        const id = `${base} ${set.at.lang} ${label} ${roles}`;
        const t = tracks.get(id) || { id, url: base, lang: set.at.lang, label, kind: roles, forced: /forced/.test(roles), files: [] };
        tracks.set(id, t);
        // im1i: drawings of the lines, not their text
        const closed = [...kidsOf(set, "ContentProtection"), ...kidsOf(rep, "ContentProtection")].length > 0;
        if (closed || /\.im\di/.test(kind) || mpd.at.type === "dynamic") { t.tries = TRIES; t.pictures = /\.im\di/.test(kind); continue; }
        const mp4 = /mp4|wvtt|stpp/i.test(kind);
        try {
          const where = [mpd, period, set, rep].reduce((u, el) => new URL(entities(kidsOf(el, "BaseURL").flatMap((b) => b.kids)[0] || "").trim() || u, u).href, base);
          t.files.push(...filesOf([period, set, rep], where, start, dur).map((f) => ({ ...f, mp4 })));
          if (t.files.length > MAX_FILES) t.tries = TRIES;
        } catch (e) {
          t.tries = TRIES;
        }
      }
    }
    return { tracks: [...tracks.values()], inside: [], total: all };
  }

  function filesOf(els, base, start, dur) {
    const some = (tag) => els.flatMap((el) => kidsOf(el, tag));
    const cuts = [...some("SegmentTemplate"), ...some("SegmentList")], files = [];
    if (!cuts.length) {
      if (!some("BaseURL").length) throw over("no file");
      return [{ url: base, at: start, from: start, len: Infinity }];
    }
    const at = Object.assign({}, ...cuts.map((c) => c.at)), scale = Number(at.timescale) || 1, zero = Number(at.presentationTimeOffset) || 0;
    const urls = cuts.flatMap((c) => kidsOf(c, "SegmentURL")).map((u) => u.at.media);
    let n = Number(at.startNumber ?? 1);
    const add = (time, len) => {
      const values = { RepresentationID: els[2].at.id, Bandwidth: els[2].at.bandwidth, Number: n++, Time: time, "": "$" };
      const name = urls.length ? urls[files.length] : at.media.replace(/\$(RepresentationID|Bandwidth|Number|Time|)(?:%0(\d\d?)d)?\$/g,
        (_, what, width) => String(values[what]).padStart(Number(width) || 0, "0"));
      if (!name || !(len > 0) || files.length >= MAX_FILES) throw over("odd");
      files.push({ url: new URL(name, base).href, at: start + (time - zero) / scale, from: start, len: len / scale, own: time / scale });
    };
    const turns = cuts.flatMap((c) => kidsOf(c, "SegmentTimeline")).flatMap((t) => kidsOf(t, "S"));
    const last = zero + dur * scale;
    let time = zero;
    for (const { at: s } of turns) {
      const len = Number(s.d), times = Number(s.r) || 0;
      time = Number(s.t ?? time);
      for (let i = 0; times < 0 ? time < last - 1e-6 : i <= times; i++, time += len) add(time, len);
    }
    if (!turns.length) for (const len = Number(at.duration); urls.length ? files.length < urls.length : time < last - scale / 100; time += len) add(time, len);
    return files;
  }

  // ---------- the tracks of a film ----------
  const FORCED = /forced|forcé|forzad|forçad|erzwungen|\bsigns\b/i;          // only what is written in the picture
  const DEAF = /\bcc\b|\bsdh\b|closed.?caption|hearing|malentendant|sourd|sord[oa]s|h[öo]rgesch|geh[öo]rlos|doven/i;
  const AUTO = /\bauto|\basr\b|generated/i;

  // {url, lang, label, kind, rank}: what the source says. What is read stays with it.
  function track(film, id, said) {
    let t = film.tracks.get(id);
    if (!t) film.tracks.set(id, t = { n: film.tracks.size + 1, tries: 0, rank: -1, lang: "" });
    if (said.rank <= t.rank) return t;
    const label = String(said.label || "").replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "").trim().slice(0, 100);
    const lang = code(said.lang) || named(label);
    return Object.assign(t, said, { label, lang: lang || t.lang || inAddress(said.url || ""), guess: !lang,
      forced: said.forced || FORCED.test(label) || /forced/i.test(said.kind), cc: said.cc || /caption/i.test(said.kind) || DEAF.test(label),
      auto: AUTO.test(label), not: t.not || /thumb|sprite|storyboard/i.test(`${said.kind} ${label}`), data: /metadata|chapters/i.test(`${said.kind} ${label}`) });
  }
  const choose = (all, lang) => all.filter((t) => (!lang || t.lang === lang) && usable(t)).sort((a, b) => score(b) - score(a))[0];
  // `on`: the page has asked for it. Among several of a service, each for a copy of the film
  // with its own times, it is the one its player has put on
  const score = (t) => (t.guess ? 0 : 100) + (t.auto ? 0 : 50) + (t.data ? 0 : 20) + (t.cc ? 0 : 10) + (t.on ? 5 : 0) + t.rank;
  const usable = (t) => !t.not && !t.forced && !t.part && !t.soon && !t.pictures && !gaveUp(t) && !(t.other > now());

  // 1. what the player declares
  // hls.js gives its tracks a file with nothing in it («data:,WEBVTT»), and puts the lines
  // in them itself: those are in the browser's memory (4)
  const hasFile = (el) => !!el.src && !(/^data:/i.test(el.src) && el.src.length < 200);
  function declared(film) {
    const v = film.v, said = [];
    for (const el of v.querySelectorAll("track")) if (hasFile(el)) said.push({ url: el.src, lang: el.srclang, label: el.label, kind: el.kind, el });
    for (const ask of [videoJs, jwPlayer, SITE.tracks]) try { if (ask) said.push(...ask(v)); } catch (e) { /* the next one */ }
    return [...new Set(said.filter((x) => x.url && typeof x.url === "string").map((x) => {
      const url = new URL(x.url, location.href).href;
      return track(film, url, { ...x, url, rank: 3 });
    }))];
  }
  // the element and what it is in, also out of a shadow root
  function around(v) {
    const all = [];
    for (let el = v; el; el = el.parentNode || el.host) all.push(el);
    return all;
  }
  // The two that keep the list of files for themselves, by what they offer to the
  // page: https://docs.videojs.com/player and https://docs.jwplayer.com
  // Video.js isn't always at hand, but its player is in the element it is in.
  function videoJsOf(v) {
    const lib = window.videojs, at = around(v);
    const known = Object.values((lib && (lib.getPlayers ? lib.getPlayers() : lib.players)) || {});
    return [...new Set([...known.filter((p) => p && p.el && at.includes(p.el())), ...at.map((el) => el.player)])]
      .filter((p) => p && typeof p.remoteTextTracks === "function");
  }
  const videoJs = (v) => videoJsOf(v).flatMap((p) => list(p.remoteTextTracks()))
    .map((t) => ({ url: t.src, lang: t.language, label: t.label, kind: t.kind }));
  function jwItem(v) {
    const el = around(v).find((x) => /(?:^|\s)jwplayer(?:\s|$)/.test(x.className));
    return (el && window.jwplayer(el.id || undefined).getPlaylistItem()) || {};
  }
  const jwPlayer = (v) => list(jwItem(v).tracks).map((t) => ({ url: t.file, lang: t.language, label: t.label, kind: t.kind }));

  // 2. the lists of the film, in the order they were asked for: the main one comes first
  function lists(film) {
    let own = [film.src];
    try {
      const { file, sources } = jwItem(film.v);
      own.push(file, ...list(sources).map((x) => x.file));
      own = own.filter(Boolean).map((u) => new URL(u, location.href).href);
    } catch (e) {
      // it isn't there
    }
    try { if (SITE.lists) own.push(...SITE.lists().filter(Boolean)); } catch (e) { /* it isn't as it was */ }
    for (const url of [...own.filter((u) => LISTS.test(u)), ...[...asked.values()].filter((f) => f.list && f.at >= film.from).map((f) => f.url)])
      if (!film.lists.has(url)) film.lists.set(url, { url, tries: 0, tracks: [] });
    return [...film.lists.values()].filter((l) => !film.inside.has(l.url));
  }
  async function readList(film, l, lang) {
    const { text, url } = await get(l.url, film, l.tries);
    if (!isList(text)) return;
    const { tracks, inside, total } = /^\s*#EXTM3U/.test(text) ? hls(text, url) : dash(text, url);
    for (const u of inside) film.inside.add(u);
    l.tracks = tracks.map((x) => { const t = track(film, x.id || x.url, { ...x, rank: 2, from: l }); if (SITE.name) SITE.name(t); return t; });
    // Is it this film's? Nothing says so, but it lasts the same. With HLS that is in
    // the list of one of its tracks.
    const fits = (n) => n > film.dur * 0.8 && n < film.dur * 1.1 + 30;
    let ours = !total || fits(total);
    const t = choose(l.tracks, lang) || choose(l.tracks);
    if (t && t.list) {
      let files;
      try {
        const r = await get(t.url, film, l.tries);
        files = piecesIn(r.text, r.url);
      } catch (e) {
        if (e.over) t.tries = TRIES;
        return;
      }
      const sum = files.reduce((n, f) => n + f.len, 0), [, part] = longest(files);
      ours = fits(sum) || fits(part);
      if (!ours && files.length === 1) ours = l.doubt = true;       // some say anything there: its lines will tell
      l.alone = Math.abs(part - film.dur) < Math.abs(sum - film.dur);
      t.files = ofFilm(l, files);
    }
    if (!ours) l.tracks = [];
  }

  // 3. loose files. Only what may be subtitles, by its address or by what the server
  // says: the rest of what the page asks for is not looked at.
  const SUBS = /sub(?:title|s(?![a-z]))|caption|timed[-_]?text|text[-_]?track|transcript/i;
  // or by its server, if it is another one: sub.example.com, opensubtitles
  const SERVER = /(?:^|[.-])subs?\d*[.-]|subtitle|caption/i;
  const SAYS = /vtt|srt|subrip|ttml|x-(?:ass|ssa)/i;
  const OTHER = /\.(?:m?js|css|map|png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|otf|mp4|m4[sav]|cmf[tva]|ts|aac|mp3|webm|wasm)$|comment|danmaku|chat|vast|vmap|\bads?\b/i;
  const LISTS = /^https?:.*(?:\.(?:m3u8|mpd)(?![a-z\d])|\/(?:manifest|playlist|master)(?:[/?(]|$))/i;
  const asked = new Map();        // address → {url, at, list}, the last one asked for at the end
  function keep(e) {
    const { name, startTime, initiatorType, contentType, responseStatus } = e;
    if (!/^https?:/.test(name) || name.length > 4000 || responseStatus >= 400 || (mine.has(name) && !asked.has(name))) return;
    const { pathname, search, hostname } = new URL(name), asks = pathname + search;
    const called = SUBS.test(asks) || IN_FORMAT.test(asks) || (hostname !== location.hostname && SERVER.test(hostname));
    const isIt = LISTS.test(name) || /mpegurl/i.test(contentType), byScript = /^(?:fetch|xmlhttprequest|track|other)$/.test(initiatorType);
    // Chrome says «application/xml» of a TTML and of a DASH list, and nothing of the
    // types it doesn't know, as the one of the .srt files (seen in Chrome 155)
    if (OTHER.test(pathname) || !(isIt || SAYS.test(contentType) || (byScript && (contentType === "application/xml" || called)))) return;
    asked.delete(name);
    asked.set(name, { url: name, at: startTime, list: isIt });
    if (asked.size > 500) asked.delete(asked.keys().next().value);
  }
  // Chrome remembers the first 250 things a page asked for: with more, the subtitles
  // may be among the ones it forgot, and loading the page again may find them
  let missed = false;
  const mine = new Set();         // what is asked for from here isn't the page's
  try {
    new PerformanceObserver((l, me, more) => {
      missed = missed || !!(more && more.droppedEntriesCount);
      for (const e of l.getEntries()) try { keep(e); } catch (err) { /* the next one */ }
    }).observe({ type: "resource", buffered: true });
  } catch (e) {
    // without it, only what the player declares
  }
  function loose(film) {
    const files = [...asked.values()].filter((f) => !f.list && f.at >= film.from).reverse(), alike = {};
    return files.map(({ url }) => {
      const same = url.split("?")[0].replace(/\d+/g, "#");
      const t = track(film, url, { url, rank: 1, label: decodeURIComponent(new URL(url).pathname.split("/").pop()), lang: "", loose: alike[same] = alike[same] || [] });
      if (t.loose) { t.loose = alike[same]; t.loose.push(t); }
      t.on = true;
      return t;
    }).concat(film.said.map((x) => track(film, x.url, { ...x, rank: 2 })));
  }

  // 4. the lines the browser holds of the tracks without a file. A track that is off
  // doesn't show them: it is put on and off again before anyone notices.
  // In Chrome, Video.js has tracks of its own instead, and leaves there the captions that
  // come inside the picture. Those show their lines when they are off, and are not touched.
  const theirs = new WeakSet();
  function kept(v) {
    try {
      const own = videoJsOf(v).flatMap((p) => list(p.textTracks())).filter((text) => text && !text.src && !list(v.textTracks).includes(text));
      for (const text of own) theirs.add(text);
      return own;
    } catch (e) {
      return [];
    }
  }
  const ids = new WeakMap();
  let made = 0;
  function inMemory(film) {
    const files = new Set(list(film.v.querySelectorAll("track")).filter(hasFile).map((el) => el.track));
    return [...list(film.v.textTracks), ...kept(film.v)].filter((text) => !files.has(text)).map((text) => {
      if (!ids.has(text)) ids.set(text, `memory ${++made}`);
      return track(film, ids.get(text), { lang: text.language, label: text.label, kind: text.kind, held: text, rank: 0, count: -1, at: 0, looks: 0, lines: new Map() });
    });
  }
  function remember(film, t) {
    // looking at one that is off tells the page that something changed: less and less
    if (t.text || t.not || now() - t.at < (t.looks > 5 && t.held.mode === "disabled" && !theirs.has(t.held) ? 10000 : 1500)) return;
    const back = lend(t.held);
    const cues = held(t.held);
    back();
    t.at = now();
    t.looks++;
    // a player may forget the ones behind; if none is known, they are of another film
    const name = (c) => `${c.start} ${c.text}`;
    if (cues.length && !cues.some((c) => t.lines.has(name(c)))) t.lines.clear();
    for (const c of cues) t.lines.set(name(c), c);
    const all = tidy([...t.lines.values()]);
    t.part = !all.length || !whole(all, film.dur);
    t.soon = !t.part && t.lines.size !== t.count;                  // there may be more coming
    t.count = t.lines.size;
    if (!t.part && !t.soon) settle(film, t, all);
  }
  // some players load the lines of a track when it is on
  function turnOn(t) {
    if (t.lent || t.count || t.held.mode !== "disabled" || theirs.has(t.held)) return;
    const back = lend(t.held);
    t.lent = true;
    setTimeout(() => { t.lent = "done"; back(); }, 8000);
  }

  // ---------- pages with their own way ----------
  const SITES = [{
    // Its tracks with the signs alone aren't always marked: by their names, the whole
    // ones are «VO» and the ones for the deaf, «MAL» (from yt-dlp's extractor)
    host: /(?:^|\.)arte\.tv$/,
    name: (t) => {
      if (/[_-]MAL[._-]/.test(t.url)) t.cc = true;
      else if (/_V(?!O)[A-Z]{0,9}[._-]/.test(t.url)) t.forced = true;
    },
  }, {
    // The page has the data of the film in an attribute, or its player asks for them.
    // That request isn't repeated from here: the site stops answering if it is asked
    // often. Most films have no subtitles: it is said soon.
    host: /(?:^|\.)(?:ok|odnoklassniki)\.ru$/,
    wait: 3000,
    tracks: (v) => {
      const at = around(v), found = [];
      for (const el of document.querySelectorAll("[data-options]")) try {
        const data = parse(el.getAttribute("data-options"));
        const meta = data.flashvars && data.flashvars.metadata;
        const { movie } = typeof meta === "string" ? parse(meta) : meta || {};
        if (data.isExternalPlayer || !movie) continue;         // the film is in another frame
        // a page may have several: the one with this video, or the one that lasts the same
        if (at.includes(el) || Math.abs(movie.duration - v.duration) < 3)
          found[at.includes(el) ? "unshift" : "push"](list(movie.subtitleTracks).map((t) => ({ url: t.url, lang: t.language })));
      } catch (e) {
        // it is something else
      }
      return found[0] || [];
    },
  }, {
    // From one talk to the next the page isn't loaded again, and with its adverts it soon
    // asks for more than Chrome remembers: the list of the second one is nowhere to be seen,
    // and only the lines drawn since the click were found. The page keeps its address with
    // the rest of what it knows of the talk (Next.js; seen on 28 Dec 2026).
    host: /(?:^|\.)ted\.com$/,
    lists: () => {
      const { route, components } = window.next.router;
      return [components[route].props.pageProps.videoData.hlsUrl];
    },
  }, {
    // Its player has loaded the subtitles before the click, and the page empties the list
    // of what it asked for: there is no finding them. The player says which ones there are
    // and loads them again, with the options of its public API (seen on 26 Dec 2026;
    // https://developers.google.com/youtube/iframe_api_reference). Then it goes back to
    // the ones that were on, or to none.
    // If they have never been on, the part of it that knows about them isn't loaded and
    // its list is empty: what the page was made with says which ones there are, and that
    // part is asked for.
    host: /(?:^|\.)youtube(?:-nocookie)?\.com$/,
    langs: (v) => [...tubeSubs(tube(v)), ...tubeTold(tube(v))].map((t) => code(t.languageCode)),
    load: (v, lang) => {
      const p = tube(v), mine = (x) => code(x.languageCode) === lang;
      const [t] = tubeSubs(p).filter(mine).sort((a, b) => (a.kind === "asr") - (b.kind === "asr"));
      if (!t) {
        if (tubeSubs(p).length || !tubeTold(p).some(mine) || typeof p.loadModule !== "function") return false;
        if (woken !== v.currentSrc) { woken = v.currentSrc; p.loadModule("captions"); }
        return null;
      }
      const on = () => p.getOption("captions", "track") || {}, before = woken === v.currentSrc ? {} : on();
      const same = (a, b) => a.languageCode === b.languageCode && a.kind === b.kind && !a.translationLanguage === !b.translationLanguage;
      if (same(before, t)) { p.setOption("captions", "reload", true); return true; }
      p.setOption("captions", "track", t);
      setTimeout(() => { if (same(on(), t)) p.setOption("captions", "track", before.languageCode ? before : {}); }, 5000);
      return true;
    },
  }];
  const tube = (v) => around(v).find((el) => typeof el.getOption === "function" && typeof el.setOption === "function");
  const tubeSubs = (p) => list(p && p.getOption("captions", "tracklist", { includeAsr: true })).filter((t) => t && t.languageCode);
  const tubeTold = (p) => {
    const said = p && typeof p.getPlayerResponse === "function" && p.getPlayerResponse();
    const { playerCaptionsTracklistRenderer: all } = (said && said.captions) || {};
    return list(all && all.captionTracks).filter((t) => t && t.languageCode);
  };
  let woken = "";                 // the video whose subtitles were off, and were asked for from here
  const SITE = SITES.find((s) => s.host.test(location.hostname)) || {};

  // ---------- 5. a part ----------
  // The last thing, when nothing can be read: the lines the browser holds so far, and
  // what changes over the picture while it plays. This counts only if it behaves like subtitles and is said in the language:
  // a line that isn't one is worse than none.
  const CONTROLS = "a,button,input,select,textarea,h1,h2,h3,h4,h5,h6,time,nav,form,ul,ol,table,[role=button],[role=slider],[role=menu],"
    + "[role=log],[role=tooltip],[role=dialog],[role=alert],[role=progressbar],[role=heading]";
  const CALLED = /sub(?:title|s(?![a-z]))|caption|\bcues?\b|text[-_]?track|timed[-_]?text/i;
  const ODD = /(?<!sub)title|chat|comment|danmaku|tooltip|control|toast|notif|\bads?\b|advert|menu|clock|time(?!d)|volume|chapter|logo|linguaminer/i;
  // how its letters look, by name, says nothing of what it is: «tracking-compact-title»
  const LOOKS = /(?<![^\s:])(?:font|leading|tracking)-\S+/g;
  // Where the page draws them is marked, for web-site.js to hide it while ours are there.
  let watch = null;               // {film, eye, places, boxes: element → {name, called, text, cues, ours}}

  const drawn = (el) => (el.host ? list(el.children).filter((x) => !/^(?:style|script)$/i.test(x.tagName)).map((x) => x.innerText).join("\n")
    : el.innerText || "").trim();
  // the text of an element, if it is where a line would be
  function lineOf(el, v, called) {
    const range = document.createRange();
    range.selectNodeContents(el);
    const b = range.getBoundingClientRect(), p = v.getBoundingClientRect();
    if (!b.width || b.left < p.left - 2 || b.right > p.right + 2 || b.top < p.top - 2 || b.bottom > p.bottom + 2 || b.height > p.height * 0.4
      || Math.abs(b.left + b.right - p.left - p.right) > p.width * 0.3 || (!called && b.top + b.bottom < p.top + p.bottom)) return "";
    const text = drawn(el);
    return text.length < 300 && (text.match(/\p{L}/gu) || []).length > 1 ? text : "";
  }

  // the biggest element around what changed that has the line and nothing else
  function boxOf(node, film) {
    const { v } = film, at = around(v), chain = [];
    const odd = (els) => ODD.test(els.map(nameOfBox).join(" ").replace(LOOKS, ""));
    if (!node || at.includes(node) || (node.closest && node.closest(CONTROLS))) return null;
    for (let el = node; el && !at.includes(el) && !el.querySelector(CONTROLS); el = el.parentNode) chain.push(el);
    const called = CALLED.test([...chain, chain.length && chain[chain.length - 1].host].map(nameOfBox).join(" "));
    while (chain.length && !lineOf(chain[chain.length - 1], v, called)) chain.pop();
    if (!chain.length) return null;
    const el = chain[chain.length - 1];
    // what it is in may be called anything («controls»), if what it says is a line of the film
    if (odd(chain) && (odd(chain.slice(0, 1)) || !read(film, drawn(el)))) return null;
    return { el, called, name: `${el.localName} ${nameOfBox(el)}` };
  }
  const nameOfBox = (el) => (el && el.getAttribute ? `${el.id} ${el.getAttribute("class") || ""}` : "");

  // whether that is in the lines read for this film: one of them, or a row of one
  const letters = (s) => s.toLowerCase().replace(/<[^>]*>|[^\p{L}\p{N}]+/gu, "");
  function read(film, text) {
    const has = film.has = film.has || { from: new Set(), lines: new Set() };
    for (const t of Object.values(film.given)) {
      if (has.from.has(t)) continue;
      has.from.add(t);
      for (const cue of t.text.split(/\n\s*\n/)) {
        const rows = cue.split("\n"), said = rows.slice(rows.findIndex((r) => r.includes("-->")) + 1);
        for (const x of [said.join(""), ...said]) has.lines.add(letters(x));
      }
    }
    return has.lines.has(letters(text)) || text.split("\n").every((r) => has.lines.has(letters(r)));
  }
  // its lines, if what it has shown behaves like subtitles
  function talks(box) {
    const cues = tidy(box.cues.filter((c) => c.end !== null).map((c) => ({ ...c })));
    const kinds = new Set(cues.map((c) => c.text.toLowerCase().replace(/[^\p{L}]+/gu, ""))).size;       // a countdown is one
    return kinds < (box.called ? 3 : 6) || kinds * 2 < cues.length || cues.filter((c) => c.end - c.start > 10).length * 4 > cues.length ? null : cues;
  }
  function mark(film, el, box) {
    if (!box.ours && box.text && read(film, box.text)) box.ours = true;
    const n = box.cues.length;
    if (!box.ours && n !== box.asked && n < 100) { box.asked = n; const cues = talks(box); box.ours = !!(cues && heard(cues)); }
    const at = box.ours && place(el, film.v);
    if (at && !at.hasAttribute("data-linguaminer-line")) at.setAttribute("data-linguaminer-line", "");
  }
  // The line itself, with what gives it its background: what is around it may be the
  // layer where the controls show later on.
  function place(el, v) {
    let x = el, r;
    for (let kid = el; kid; kid = list(x.children).find((k) => k.innerText && drawn(k) === drawn(x))) x = kid;
    const size = (k) => k.getBoundingClientRect(), small = size(x.host || x);
    while (x !== el && x.parentNode && !x.parentNode.host && size(x.parentNode).width <= small.width + 80 && size(x.parentNode).height <= small.height + 60) x = x.parentNode;
    // inside a component of its own, where the style of web-site.js doesn't get
    for (r = x; r.parentNode;) r = r.parentNode;
    if (r.host && !around(v).includes(r)) return r.querySelector(CONTROLS) ? null : r.host;
    return x.host || x;
  }

  function follow(v, el, box) {
    const t = v.currentTime, text = el.isConnected ? lineOf(el, v, box.called) : "", before = box.text;
    if (text === before) { if (text) mark(watch.film, el, box); return; }       // made again, or its file has just come
    box.text = text;
    write(v, box, t, text, before);
    if (text) mark(watch.film, el, box);
  }
  function write(v, box, t, text, before) {
    const last = box.cues[box.cues.length - 1];
    if (last && last.end === null) {
      if (before && text.startsWith(before)) { last.text += text.slice(before.length); return; }      // word by word
      last.end = t > last.start && t - last.start < 15 ? t : last.start + 3;                            // or the film jumped
    }
    if (!text || v.paused || box.cues.length > 5000) return;
    // live ones roll: the line before is still there, above the new one
    const was = before.split("\n"), is = text.split("\n");
    let same = Math.min(was.length, is.length);
    while (same && was.slice(-same).join("\n") !== is.slice(0, same).join("\n")) same--;
    if (same < is.length) box.cues.push({ start: t, end: null, text: is.slice(same).join("\n") });
  }

  function watchScreen(film) {
    const { v } = film;
    if (!watch) {
      const boxes = new Map();
      const see = (nodes) => {
        try {
          for (const node of nodes.slice(0, 50)) {
            let el = node;
            while (el && !boxes.has(el)) el = el.parentNode;
            const found = !el && boxOf(node, watch.film);
            if (found) {
              // one that is made again with each line goes on where the one before was
              const [gone, was] = [...boxes].find(([x, b]) => !x.isConnected && b.name === found.name) || [];
              if (gone) boxes.delete(gone);
              if (boxes.size < 50) boxes.set(el = found.el, was || { name: found.name, called: found.called, text: "", cues: [] });
            }
            if (el) follow(v, el, boxes.get(el));
          }
        } catch (e) {
          // the page changed under it: the next one
        }
      };
      // Of a line that is new, the browser says where it has been put, and that may be what
      // holds the video: the line is what has been added
      const eye = new MutationObserver((changes) => see([...new Set(changes.flatMap((c) => [c.target, ...(c.addedNodes || [])])
        .map((x) => (x.nodeType === 3 ? x.parentNode : x)))]));
      watch = { film, eye, see, boxes, places: new Set() };
    }
    for (const [el, box] of watch.boxes) follow(v, el, box);          // one may be hidden without changing
    // the player: what is about the size of the video, or two steps from it
    const size = v.getBoundingClientRect(), near = around(v).slice(1);
    const far = near.findIndex((el, i) => i > 1 && !el.host && el.getBoundingClientRect && el.getBoundingClientRect().height > size.height * 1.4);
    const at = near.slice(0, far < 0 ? undefined : far), roots = (el) => list(el.querySelectorAll("*")).filter((x) => x.shadowRoot).map((x) => x.shadowRoot);
    const places = [...at.filter((el) => el.host), at.filter((el) => el.querySelectorAll).pop()].filter(Boolean);
    for (let i = 0; i < places.length && i < 200; i++) {
      places.push(...roots(places[i]).filter((r) => !places.includes(r)));
      if (watch.places.has(places[i])) continue;
      watch.places.add(places[i]);
      watch.eye.observe(places[i], { subtree: true, childList: true, characterData: true });
      // a line of the film that is there already
      watch.see(list(places[i].querySelectorAll("*")).slice(0, 3000).filter((x) => list(x.children).every((k) => k.localName === "br")
        && x.innerText && read(film, x.innerText.trim())));
    }
  }
  function stopWatching() {
    if (watch) watch.eye.disconnect();
    watch = null;
  }

  // what there is, in {lang: {cues, label}}
  function parts(film, all) {
    const found = {};
    const add = (lang, cues, label) => {
      if (lang && !(found[lang] && found[lang].cues.length >= cues.length)) found[lang] = { cues, label: `${label} (partial)` };
    };
    if (film.dur === Infinity) return found;
    for (const t of all.filter((x) => x.part && x.lines && !x.not && !x.forced)) {
      const cues = tidy([...t.lines.values()]);
      if (isTalk(cues)) add(t.lang || heard(cues), cues, t.label || t.lang);
    }
    for (const box of watch ? watch.boxes.values() : []) {
      const cues = talks(box);
      if (cues) add(heard(cues), cues, "the lines as they show");
    }
    return found;
  }

  // ---------- what is playing ----------
  function videosIn(place) {
    return [...place.querySelectorAll("video,audio"),
            ...list(place.querySelectorAll("*")).flatMap((el) => (el.shadowRoot ? videosIn(el.shadowRoot) : []))];
  }
  let watched = null, videos = [], looked = -Infinity;
  function theVideo() {
    if (now() - looked > 2000 || !watched || !watched.isConnected) { videos = videosIn(document); looked = now(); }
    // there may be others: adverts, the same film in small, one that plays alone and mute
    const size = (v) => { const b = v.getBoundingClientRect(); return b.width * b.height || (v.localName === "audio" && v.duration > 30 ? 1 : 0); };
    const worth = (v) => size(v) * (v.paused ? 1 : 4) * (v.muted ? 1 : 2) * (v === watched ? 2 : 1);
    const all = videos.filter((v) => v.isConnected && (v.currentSrc || v.srcObject) && size(v) > 0);
    watched = all.reduce((a, b) => (a && worth(a) >= worth(b) ? a : b), null);
    return watched;
  }

  const films = [];               // the last ones
  let count = 0;
  function filmOf(v) {
    const src = v.currentSrc || `object ${Math.round(v.duration)}`;
    let film = films.find((f) => f.v === v && f.src === src);
    if (!film) {
      films.push(film = { id: `w${++count}`, v, src, page: location.href, tracks: new Map(), lists: new Map(), inside: new Set(), said: [], given: {}, part: {}, left: MAX_BYTES,
        from: films.length ? now() - BEFORE : 0 });
      if (films.length > 6) films.shift();
    }
    film.dur = v.duration;
    if (film.dur > 0 && film.since === undefined) film.since = now();
    return film;
  }

  // After changing the video, a page may keep the tracks of the one before for a moment.
  // The same text is only good if it is the same film, in another quality.
  function ofAnother(film, t, all) {
    if (!films.some((f) => f !== film && Math.abs(f.dur - film.dur) >= 1
      && Object.values(f.given).some((x) => x.text === t.text))) return false;
    for (const x of all) if (x.rank === t.rank) x.other = t.from && x.from === t.from ? Infinity : now() + 5000;
    t.other = Infinity;
    return true;
  }

  // Another quality or server of the same film has another address, and the page doesn't ask
  // again for a file it has. It is the same one if the page goes on drawing its lines, two at
  // least and when they were said there (a «previously» has them at another moment); or,
  // when nothing else has been found, if it lasts the same on the same page and the file
  // was one the player asks for on its own: a track goes away with its video.
  function before(film, lang, late) {
    const drawn = [...(watch ? watch.boxes.values() : [])].flatMap((b) => b.cues.slice(-10)).filter((c) => letters(c.text).length > 5);
    for (const f of [...films].reverse()) {
      const t = f !== film && f.given[lang];
      if (!t) continue;
      const when = new Map();         // each line, and the times it is said
      if (drawn.length > 1)
        for (const [, h, m, s, said] of t.text.matchAll(/^(\d+):(\d+):([\d.]+) -->.*\n((?:.+\n?)*)/gm))
          when.set(letters(said), [...(when.get(letters(said)) || []), h * 3600 + m * 60 + +s]);
      const kept = new Set(drawn.map((c) => ({ said: letters(c.text), at: c.start }))
        .filter((c) => (when.get(c.said) || []).some((x) => Math.abs(x - c.at) < 60)).map((c) => c.said));
      const apart = t.loose || f.said.some((x) => x.url === t.url);
      if (kept.size < 2 && !(late && apart && f.page === film.page && Math.abs(f.dur - film.dur) < 1)) continue;
      Object.assign(film, { from: f.from, said: f.said, tracks: f.tracks });       // for the one put on later
      return t;
    }
    return null;
  }

  // The ad that goes before in the same <video>, with the film's tracks already there:
  // most of their lines come after its end.
  function longer(film, t) {
    if (!(film.dur > 0 && film.dur < 180)) return false;
    const starts = [...t.text.matchAll(/^(?:(\d+):)?(\d+):([\d.]+) -->/gm)].map((m) => (m[1] || 0) * 3600 + m[2] * 60 + +m[3]);
    if (starts.filter((s) => s > film.dur).length * 2 <= starts.length) return false;
    t.other = now() + 5000;
    return true;
  }

  // A player that can be asked to load them: once for each language. True while it does.
  // SITE.load says true if it has been asked, null if it isn't ready yet and false if it
  // hasn't got them: it is looked at again, they may be turned on later.
  function loading(film, lang) {
    if (!SITE.load) return false;
    const all = film.asked = film.asked || {}, a = all[lang] = all[lang] || { again: 0, from: now() };
    if (!a.done && now() >= a.again) {
      let r = false;
      try { r = SITE.load(film.v, lang); } catch (e) { /* it isn't as it was */ }
      if (r) Object.assign(a, { done: true, from: now() });
      a.soon = r === null;
      a.again = now() + (a.soon ? 0 : 3000);
    }
    return (a.done || a.soon) && now() - a.from < WAIT;
  }

  // the track in that language, null while it is still looking, or {state}
  function find(film, lang) {
    const all = declared(film);
    const best = () => choose(all, lang);
    let t = best();
    if (!t || t.guess) {
      if (!(film.dur > 0)) return null;                 // nothing is loaded yet
      const known = lists(film), left = known.filter((l) => !l.done && !gaveUp(l) && (l.tries || known.filter((x) => x.tries).length < MAX_LISTS));
      const next = left.find((l) => !(now() < l.again));
      if (next && !left.some((l) => l.busy)) attempt(next, (l) => readList(film, l, lang));
      if (left.length) return null;
      const listed = known.flatMap((l) => l.tracks);
      // what a player asks for one by one are the pieces of its list
      const good = listed.some(usable);                 // or the list was of another video of the page
      all.push(...listed, ...loose(film).filter((x) => !all.includes(x) && !(good && x.loose && (x.loose.length > 2 || !x.lang))));
      if (!best()) {
        const mine = inMemory(film);
        for (const x of mine) if (x.lang === lang || !x.lang) remember(film, x);
        all.push(...mine);
      }
      t = best();
    }
    if (t && t.text) return longer(film, t) || ofAnother(film, t, all) ? null : t;
    if (t) { attempt(t, (x) => readTrack(film, x)); return soFar(film, t, lang); }
    const unknown = all.filter((x) => x.guess && x.url && !x.text && usable(x)).slice(0, MAX_GUESS);
    for (const x of unknown) attempt(x, (y) => readTrack(film, y));
    if (unknown.length) return unknown.map((x) => soFar(film, x, lang)).find(Boolean) || null;
    if (loading(film, lang)) return null;
    watchScreen(film);
    const late = now() - film.since >= (SITE.wait || WAIT), was = before(film, lang, late);
    if (was || !late) return was;
    const some = parts(film, all), last = film.part[lang], many = some[lang] && some[lang].cues.length;
    if (many && (!last || (many > last.many && now() - last.at > 5000)))
      film.part[lang] = { n: `part${many}`, many, at: now(), label: some[lang].label, text: vtt(some[lang].cues), partial: true };
    if (film.part[lang]) return film.part[lang];

    const left = all.filter((x) => x.lang === lang && !x.not && !x.forced && !(x.other > now()));
    for (const x of left) if (x.held) turnOn(x);
    if (left.some((x) => x.lent === true || x.soon)) return null;
    if (left.length) return { state: left.every((x) => x.pictures) ? "pictures" : "failed" };
    let more = [];
    try { more = SITE.langs ? SITE.langs(film.v) : []; } catch (e) { /* only the ones that were seen */ }
    if (more.includes(lang)) return { state: "failed", has: true };      // there are, and they couldn't be read
    return { state: "none", langs: [...new Set([...all.filter((x) => x.lang && !x.not && !x.forced).map((x) => x.lang), ...Object.keys(some), ...more])]
      .filter((l) => l !== lang).sort() };
  }

  // content.js asks twice a second. `have`: the last answer it got
  let question = null, asker = null;
  document.addEventListener("linguaminer:want-subs", (e) => {
    try {
      question = parse(e.detail);
      // content.js may ask from the video itself, and then there is nothing to choose
      const from = e.composedPath()[0];
      asker = /^(?:video|audio)$/.test(from.localName) ? from : null;
    } catch (err) {
      return;
    }
    look();
  });
  // Of the ones a service has, the first in the language is given before anyone chooses.
  // If the player puts on another later, it is that one: each is of a copy of the film.
  function putOn(film, lang) {
    const now = film.given[lang];
    if (!now || !film.said.length) return null;
    const last = [...asked.values()].filter((f) => !f.list && f.at >= film.from).map((f) => film.tracks.get(f.url) || {})
      .filter((t) => t.lang === lang && !t.guess && film.said.some((x) => x.url === t.url)).pop();
    if (!last || last === now || !usable(last)) return null;
    if (last.text) return last;
    attempt(last, (t) => readTrack(film, t));
    return null;
  }

  function look() {
    try {
      const { lang, have } = question || {};
      const v = typeof lang === "string" && lang ? asker || theVideo() : null;
      if (!v) return;
      const film = filmOf(v);
      if (watch && watch.film !== film) stopWatching();
      const t = putOn(film, lang) || film.given[lang] || find(film, lang);
      if (!t) return;
      if (t.text && !t.partial) { film.given[lang] = t; watchScreen(film); }       // the player goes on drawing its own
      const key = [film.id, lang, t.state || "ok", t.n || (t.langs || []).join("+")].join("/");
      if (key === have) return;
      question.have = key;
      const label = t.text && `${t.label || t.lang}${t.guess ? ` (${t.lang}?)` : ""}`;
      document.dispatchEvent(new CustomEvent("linguaminer:subs", { detail: JSON.stringify({ key, film: film.id, lang,
        ...(t.text ? { state: "ok", label, format: "vtt", text: t.text, partial: t.partial } : { ...t, missed: missed || undefined }) }) }));
    } catch (err) {
      // whatever happens here, the page doesn't notice
    }
  }
})();
