// The images for the README and the tutorial, for a Playwright page (the "run
// code" tool of its MCP, or `await clips(page)` in a script).
// Each clip is a script: a drawn mouse is moved and one frame is saved per step,
// with its duration in the name (0007_1200.png). See README.md.
async (page) => {
  const APP = "http://127.0.0.1:8979", ANKI = "http://127.0.0.1:65010";
  const OUT = "/tmp/lm-docs/frames/";                  // change it if you use another folder
  const WANT = [];                                     // empty: all
  let H = 580;                                         // what gets saved: there is nothing below
  let name = "", n = 0, pos = [600, 540];

  // ---------- recording ----------
  const frame = async (ms) => {
    await page.screenshot({ path: `${OUT}${name}/${String(n++).padStart(4, "0")}_${Math.round(ms)}.png`,
      clip: { x: 0, y: 0, width: 1200, height: H } });
  };
  const live = async (k = 5, ms = 60) => { for (let i = 0; i < k; i++) { await frame(ms); await page.waitForTimeout(25); } };
  const cursor = () => page.evaluate(([x, y]) => {
    let c = document.getElementById("demo-cursor");
    if (!c) {
      c = document.createElement("div"); c.id = "demo-cursor";
      c.style.cssText = "position:fixed;z-index:2147483647;pointer-events:none;left:0;top:0";
      c.innerHTML = '<svg width="26" height="30" viewBox="0 0 26 30"><path d="M3 2v21l5.6-5 3.5 8.2 4-1.7-3.5-8.1h7.6z" fill="#111" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/></svg>';
      document.body.append(c);
    }
    // "Resumed at 0:12" would cover the video in every clip
    if (!document.getElementById("demo-css")) document.head.insertAdjacentHTML("beforeend", '<style id="demo-css">#toast{display:none!important}</style>');
    c.style.transform = `translate(${x - 3}px, ${y - 2}px)`;
  }, pos);
  const move = async (to, k = 11) => {
    const [x0, y0] = pos;
    for (let i = 1; i <= k; i++) {
      const e = 0.5 - Math.cos(Math.PI * i / k) / 2;
      pos = [x0 + (to[0] - x0) * e, y0 + (to[1] - y0) * e];
      await page.mouse.move(...pos); await cursor(); await frame(40);
    }
  };
  const at = async (sel, dx = 0.5, dy = 0.5) => {
    const b = await page.locator(sel).first().boundingBox();
    return [b.x + b.width * dx, b.y + b.height * dy];
  };
  const click = async (button = "left") => {
    await page.evaluate(([x, y]) => {
      const r = document.createElement("div"); r.id = "demo-ring";
      r.style.cssText = `position:fixed;z-index:2147483646;pointer-events:none;left:${x - 17}px;top:${y - 17}px;width:34px;height:34px;border-radius:50%;border:3px solid #8b7cf8`;
      document.body.append(r);
    }, pos);
    await frame(110);
    await page.mouse.click(...pos, { button });
    await page.evaluate(() => document.getElementById("demo-ring")?.remove());
  };
  // the key being pressed, drawn at the bottom centre
  const key = async (k, label = k.toUpperCase()) => {
    await page.evaluate((l) => {
      const d = document.createElement("div"); d.id = "demo-key"; d.textContent = l;
      d.style.cssText = "position:fixed;z-index:2147483646;left:24px;top:480px;min-width:52px;padding:10px 16px;text-align:center;font:600 22px -apple-system,sans-serif;color:#fff;background:#26262b;border:1px solid #6b6b75;border-bottom-width:4px;border-radius:9px";
      document.body.append(d);
    }, label);
    await frame(380);
    await page.keyboard.press(k);
    await frame(120);
    await page.evaluate(() => document.getElementById("demo-key")?.remove());
  };

  // ---------- the app ----------
  const load = async (url) => {
    await page.goto("about:blank"); await page.goto(url);
    await page.waitForTimeout(1200); await cursor();
  };
  const seek = async (t, wait = 350) => {
    await page.evaluate((t) => { const v = document.getElementById("video"); v.muted = true; v.pause(); v.currentTime = t; }, t);
    await page.waitForTimeout(wait);
  };
  const play = async (from, to, step = 0.25) => {        // no rush: one frame per step
    for (let t = from; t < to; t += step) { await seek(t, 90); await frame(step * 1000); }
  };
  const open = async (t, side = false) => {              // episode 1, with the large video
    await load(APP + "/");
    // the app remembers the sidebar from one time to the next
    const shown = await page.evaluate(() => document.getElementById("sidebar").getBoundingClientRect().right > 0);
    if (shown !== side) await page.click("#sb-toggle");
    await page.locator(".scard", { hasText: "Folge 1" }).first().click();
    await page.waitForTimeout(1300); await seek(t, 700); await cursor();
  };
  const word = (w) => at(`#overlay-ca .t:text-is("${w}")`);
  const popup = async (w) => {
    await move(await word(w)); await click();
    await page.waitForFunction(() => {
      const p = document.getElementById("word-pop");
      return !p.hidden && document.getElementById("wp-senses").textContent.trim()
        && document.getElementById("wp-sentence-es").textContent.trim();
    }, null, { timeout: 20000 });
    await page.waitForTimeout(500);
  };
  const reset = (lemma, status = "unknown") => page.request.post(APP + "/api/words/status", { data: { lemma, status } });

  const card = async () => {                             // the card in Anki, front and back
    await page.setViewportSize({ width: 1200, height: H });
    await load(ANKI + "/card.html"); await page.waitForTimeout(400);
    await page.evaluate(() => document.getElementById("demo-cursor").remove());
    await frame(1700); await page.evaluate(() => show("back")); await page.waitForTimeout(300); await frame(3000);
    await page.setViewportSize({ width: 1200, height: 700 });
  };

  const CLIPS = {
    demo: async () => {
      await reset("welle"); await open(12.2);
      await play(12.2, 14.9); await popup("Wellen"); await frame(2300);
      await key("q"); await page.waitForTimeout(1500); await frame(1700);
      await card();
    },
    "01-library": async () => {
      await open(0, true);
      // as in an app that is already set up, whatever this one has downloaded and with its guide closed
      await page.request.post(APP + "/api/settings", { data: { guide: "done" } });
      await page.route("**/api/setup-status", async (r) => { const j = await (await r.fetch()).json();
        await r.fulfill({ json: { ...j, ready: true, has_sessions: true, checks: Object.fromEntries(Object.keys(j.checks).map((k) => [k, true])) } }); });
      await load(APP + "/"); await frame(2600);
      // what to watch comes first; the videos you already have are further down
      const down = await page.evaluate(() => document.getElementById("yours").getBoundingClientRect().top - 70);
      for (let i = 1; i <= 12; i++) {
        await page.evaluate((y) => window.scrollTo(0, y), down * (0.5 - Math.cos(Math.PI * i / 12) / 2)); await frame(50);
      }
      await frame(900);
      await move(await at('.scard:has-text("Folge 1")', 0.5, 0.35)); await frame(500); await click();
      await page.waitForTimeout(1300); await seek(2.6); await frame(2200);
      await page.unrouteAll();
    },
    "02-colors": async () => {
      await reset("welle"); await open(7.6); await frame(1700);
      for (const t of [11.2, 14.4]) { await key("d"); await seek(t); await frame(1500); }
      await move(await word("Wellen")); await frame(900);
      await move(await at("#rec-chip")); await frame(1600);
    },
    "03-mining": async () => {
      await reset("mitbringen"); await open(28.6); await frame(700);
      await popup("bringe"); await frame(2400);
      await key("Shift+Q", "⇧ Q"); await page.waitForTimeout(2500); await frame(2600);
      await move(await at("#c-send")); await click(); await page.waitForTimeout(1500); await frame(2000);
    },
    "04-transcript": async () => {
      await reset("welle"); await open(0.4); await frame(900);
      await move(await at('#subs > :nth-child(4)', 0.6, 0.5)); await frame(300); await click();
      await seek(8); await frame(1400);
      await move([560, 545]); await key("r"); await page.waitForTimeout(500); await seek(14.6); await frame(2200);
    },
    "05-words": async () => {
      await open(14.6); await frame(600);
      await move(await at("#tab-words")); await click(); await page.waitForTimeout(500); await frame(1700);
      await page.evaluate(() => document.querySelector("#words-list .st-unknown").scrollIntoView({ block: "center" }));
      await page.waitForTimeout(300); await frame(900);
      await move(await at("#words-list .st-unknown")); await click("right");
      await page.waitForTimeout(400); await frame(1500);
      await page.evaluate(() => document.getElementById("vocab-level-btn").scrollIntoView({ block: "center" }));
      await page.waitForTimeout(300); await move(await at("#vocab-level-btn")); await click(); await page.waitForTimeout(600);
      await page.click("#lv-back"); await page.waitForTimeout(300); await frame(2600);   // 1,001–1,500: everyday words
    },
    "06-settings": async () => {
      await load(APP + "/#ajustes"); await page.waitForTimeout(600);
      await page.evaluate(() => { document.getElementById("set-port").value = ""; });      // the fake Anki's one
      await frame(1800);
      for (const id of ["sec-ajustes-anki", "sec-ajustes-deepl"]) {
        await page.evaluate((id) => document.getElementById(id).scrollIntoView({ block: "start" }), id);
        await page.waitForTimeout(300); await frame(1700);
      }
      await page.evaluate(() => document.getElementById("set-rec-level").closest("section").scrollIntoView({ block: "center" }));
      await page.waitForTimeout(300); await move(await at("#set-rec-level")); await frame(2000);
    },
    "anki-card": async () => {
      await reset("welle"); await open(14.6); await popup("Wellen");
      await page.keyboard.press("q"); await page.waitForTimeout(1800); await card();
    },
    // the guide, as on day one: no videos and Anki closed until it is opened
    "00-guide": async () => {
      H = 760; await page.setViewportSize({ width: 1200, height: H });    // the extension step is the tallest
      await open(0, true);
      const checks = { ffmpeg: true, espeak: true, spacy: true, translator: true, forms: true, dictionary: true, tts: true, anki: false };
      await page.route("**/api/setup-status", (r) => r.fulfill({ json: { checks, ready: checks.anki, has_sessions: false } }));
      await page.route("**/api/anki/status", (r) => r.fulfill({ json: { up: checks.anki, port: 8765, reason: checks.anki ? "ok" : "down", diag: {}, decks: [], deck: "", model: "", pending: 0 } }));
      await page.route("**/api/netflix/guide", async (r) => { const j = await (await r.fetch()).json(); await r.fulfill({ json: { ...j, asb: false, ext: false } }); });
      await load(APP + "/"); await page.evaluate(() => { GUIDE.where = SETTINGS.guide_where = null; guideGo("how"); }); await page.waitForTimeout(300); await frame(2300);
      const next = async () => { await move(await at("#gd-next"), 8); await click(); await page.waitForTimeout(350); };
      await next(); await frame(1500);                                    // the language, already downloaded
      await next(); await frame(900);
      await move(await at('.gd-choice[data-v="netflix"]')); await click(); await page.waitForTimeout(400); await frame(2300);
      await next(); await frame(2300);                                    // the extension is on screen: the first card
      await next(); await frame(2300);                                    // and Anki, which ticks itself on opening it
      checks.anki = true; await page.waitForTimeout(3200); await frame(2000);
      await page.unrouteAll(); H = 580; await page.setViewportSize({ width: 1200, height: 700 });
    },
  };

  CLIPS["demo-light"] = CLIPS.demo;                    // the README one, for whoever has GitHub in light mode

  // single screenshots
  const STILLS = {
    reader: async () => {
      await load(APP + "/#lector"); await page.locator("#books [data-open]").first().click();
      await page.waitForTimeout(1200);
      await page.mouse.move(1180, 600); await page.waitForTimeout(500);   // so it isn't left on top of a word
      await page.locator('#reader-page .t:text-is("Kugel")').nth(1).click(); await page.waitForTimeout(3500);
    },
    "reader-sentence": async () => { await page.keyboard.press("Escape"); await page.click("#reader-mode"); await page.waitForTimeout(2500); },
  };

  await page.setViewportSize({ width: 1200, height: 700 });
  const made = [];
  for (const [k, run] of Object.entries(CLIPS)) {
    if (WANT.length && !WANT.includes(k)) continue;
    name = k; n = 0; pos = [600, 540];
    await page.emulateMedia({ colorScheme: k.endsWith("-light") ? "light" : "dark" });
    try { await run(); made.push([k, n]); } catch (e) { made.push([k, String(e).slice(0, 300)]); }
  }
  for (const [k, run] of Object.entries(STILLS)) {
    if (WANT.length && !WANT.includes("reader")) continue;
    await page.emulateMedia({ colorScheme: "dark" });
    try {
      await run(); await page.evaluate(() => document.getElementById("demo-cursor")?.remove());
      await page.screenshot({ path: `${OUT}${k}.png` }); made.push(k);
    } catch (e) { made.push([k, String(e).slice(0, 300)]); }
  }
  return made;
}
