// The bench: opens each page of pages.mjs in a real Chrome with the extension, clicks
// its icon as a person would and looks at what comes out. See README.md.
//   node run.mjs --chrome <binary> --ext <folder> --app 8979 [--shots <folder>] [page…]
import { spawn } from "child_process"; import fs from "fs"; import os from "os"; import path from "path";
import { LINES, PAGES, PORT, url } from "./pages.mjs";
const args = process.argv.slice(2), opt = {}, only = [];
for (let i = 0; i < args.length; i++) if (args[i].startsWith("--")) opt[args[i].slice(2)] = args[++i]; else only.push(args[i]);
const APP = opt.app || "8979", AT_ONCE = +(opt.at || 5), WAIT = 14000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "player-bench-"));

const chrome = spawn(opt.chrome, ["--headless=new", "--remote-debugging-pipe", "--enable-unsafe-extension-debugging",
  `--user-data-dir=${dir}`, "--no-first-run", "--no-default-browser-check", "--use-mock-keychain", "--mute-audio",
  "--autoplay-policy=no-user-gesture-required", "--disable-background-networking", "--window-size=1280,900",
  "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
  // the pages, as if they came from the internet: Chrome is stricter with those
  `--ip-address-space-overrides=127.0.0.1:${PORT}=public`,
  "--host-resolver-rules=MAP *.localhost 127.0.0.1, MAP *.test 127.0.0.1, MAP ok.ru 127.0.0.1, MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
  "about:blank"], { stdio: ["ignore", "ignore", "ignore", "pipe", "pipe"] });
let last = 0, buf = ""; const waiting = new Map(), hear = new Set();
chrome.stdio[4].on("data", (d) => {
  buf += d.toString("utf8");
  for (let i; (i = buf.indexOf("\0")) >= 0;) {
    const m = JSON.parse(buf.slice(0, i)); buf = buf.slice(i + 1);
    if (m.id) { waiting.get(m.id)?.(m); waiting.delete(m.id); } else hear.forEach((h) => h(m));
  }
});
const cdp = (method, params = {}, sessionId) => new Promise((ok) => {
  const id = ++last; waiting.set(id, ok); setTimeout(() => { if (waiting.delete(id)) ok({ error: { message: `${method}: no answer` } }); }, 8000);
  chrome.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + "\0");
});

const loaded = await cdp("Extensions.loadUnpacked", { path: path.resolve(opt.ext) });
if (loaded.error) { console.error("extension:", loaded.error.message); chrome.kill(); process.exit(2); }
const EXT = loaded.result.id;
// on install it opens its welcome page: out of the way before opening the others
for (let i = 0; i < 20; i++) {
  const w = (await cdp("Target.getTargets")).result.targetInfos.find((t) => t.type === "page" && /extension\.html/.test(t.url));
  if (w) { await cdp("Target.closeTarget", { targetId: w.targetId }); break; }
  await sleep(200);
}

const DEEP = "const deep=(root,sel)=>{const a=[...root.querySelectorAll(sel)];for(const e of root.querySelectorAll('*'))if(e.shadowRoot)a.push(...deep(e.shadowRoot,sel));return a};";
const FILM = DEEP + "const big=deep(document,'video,audio').sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight).find(v=>v.duration>60)||deep(document,'video,audio')[0];";

async function visit(id) {
  const page = PAGES[id], want = page.expect, out = { id, bad: [], hard: !!want.hard };
  const frames = new Map();                                    // session -> { url, parent, frameId }
  const errors = [];
  const { targetId } = (await cdp("Target.createTarget", { url: "about:blank", newWindow: true })).result;
  const main = (await cdp("Target.attachToTarget", { targetId, flatten: true })).result.sessionId;
  const ears = (m) => {
    if (!frames.has(m.sessionId)) return;
    const p = m.params;
    if (m.method === "Target.attachedToTarget") join(p.sessionId, p.targetInfo.url, m.sessionId, p.targetInfo.targetId);
    if (m.method === "Target.detachedFromTarget") frames.delete(p.sessionId);
    if (m.method === "Page.frameNavigated" && !p.frame.parentId) frames.get(m.sessionId).url = p.frame.url;
    if (m.method === "Page.frameNavigated" && p.frame.parentId && frames.get(m.sessionId).frameId === p.frame.id) frames.get(m.sessionId).url = p.frame.url;
    if (m.method === "Runtime.exceptionThrown") errors.push((p.exceptionDetails.exception?.description || p.exceptionDetails.text).split("\n")[0].slice(0, 160));
  };
  const join = async (s, u, parent, frameId) => {
    frames.set(s, { url: u, parent, frameId });
    await Promise.all([cdp("Runtime.enable", {}, s), cdp("Page.enable", {}, s),
      cdp("Target.setAutoAttach", { autoAttach: true, waitForDebuggerOnStart: false, flatten: true }, s)]);
  };
  hear.add(ears);
  const ev = async (x, s) => {
    const r = await cdp("Runtime.evaluate", { expression: `(async()=>{${x}})()`, awaitPromise: true, returnByValue: true, userGesture: true }, s);
    if (r.error || r.result.exceptionDetails) throw new Error((r.error || r.result.exceptionDetails.exception || {}).message || r.result.exceptionDetails?.exception?.description || "?");
    return r.result.result.value;
  };
  const find = (re) => [...frames].find(([, f]) => re.test(f.url));
  // a frame may have gone somewhere else before we were listening
  const where = async () => {
    const now = new Map((await cdp("Target.getTargets", { filter: [{ type: "iframe" }] })).result.targetInfos.map((t) => [t.targetId, t.url]));
    for (const f of frames.values()) if (now.has(f.frameId)) f.url = now.get(f.frameId);
  };
  const app = () => find(new RegExp(`^http://127\\.0\\.0\\.1:${APP}/.*embed=`));
  const until = async (f, ms) => { for (const end = Date.now() + ms; Date.now() < end; await sleep(200)) { const v = await Promise.resolve(f()).catch(() => null); if (v) return v; } return null; };
  // the session of the frame that has the film: the page's own or one of its iframes
  const filmFrame = () => until(async () => {
    for (const [s, f] of frames) if (!/^chrome-extension|:\d+\/\?embed/.test(f.url) && await ev(FILM + "return !!big&&big.readyState>0", s).catch(() => 0)) return s;
    return null;
  }, 9000);
  const taken = new Set();
  const shot = async (more = "") => {
    if (!opt.shots || taken.has(more)) return;
    taken.add(more); fs.mkdirSync(opt.shots, { recursive: true });
    const s = await cdp("Page.captureScreenshot", { format: "jpeg", quality: 60 }, main);
    if (s.result) fs.writeFileSync(path.join(opt.shots, `${id}${more}.jpg`), Buffer.from(s.result.data, "base64"));
  };
  try {
    await join(main, "", null, targetId);
    await cdp("Page.navigate", { url: url(id) }, main); await sleep(1500);
    const tab = (await cdp("Target.getTargets", { filter: [{ type: "tab" }] })).result.targetInfos.find((t) => t.url === url(id));
    const click = () => cdp("Extensions.triggerAction", { id: EXT, targetId: tab.targetId });
    const clicked = await click(); if (clicked.error) out.bad.push(`icon: ${clicked.error.message}`);
    if (page.late) for (const [s] of frames) await ev(`document.querySelector(${JSON.stringify(page.late)})?.click()`, s).catch(() => 0);
    const F = await filmFrame();
    if (F) await ev(FILM + "big.muted=true;await big.play().catch(()=>0)", F);
    if (want.says) {
      // there is nothing to go over: it has to say why
      const said = () => ev("return [...document.querySelectorAll('div')].filter(d=>d.style.zIndex==='2147483001').map(d=>d.textContent).join(' ')", main);
      if (!(await until(async () => want.says.test(await said()), 12000))) out.bad.push(`it doesn't say ${want.says}`);
      await where(); if (app()) out.bad.push("there is an overlay");
      await shot(); return out;
    }
    const over = await until(async () => { await where(); return app(); }, 9000);
    if (!over) { out.bad.push("no overlay"); return out; }
    const A = over[0];
    const count = () => ev("return typeof SEGS==='undefined'?-1:SEGS.length", A);
    const goal = want.lines === "all" ? LINES.length : want.lines;
    await until(async () => (await count()) >= Math.max(goal, 1), goal ? want.wait || WAIT : 7000);
    out.lines = await count();
    if (goal ? out.lines < goal : out.lines > 0) out.bad.push(`lines ${out.lines}, wanted ${want.lines}`);
    if (want.lines === "all" && out.lines > LINES.length) out.bad.push(`lines ${out.lines}: repeated or of something else`);
    if (want.text && !(await ev("return SEGS.map(s=>s.text).join(' ')", A)).includes(want.text)) out.bad.push(`the text lost its «${want.text}»`);
    if (want.clear) {
      // the same piece of the film with LinguaMiner over it and without: it has to be equal
      const r = await ev(FILM + "big.pause();big.currentTime=20;await new Promise(r=>setTimeout(r,900));const b=big.getBoundingClientRect();return [b.left+b.width*.3,b.top+b.height*.3,b.width*.4,b.height*.25]", F);
      const piece = async () => (await cdp("Page.captureScreenshot", { format: "png", clip: { x: r[0], y: r[1], width: r[2], height: r[3], scale: 1 } }, main)).result.data;
      const show = (v) => ev(`for(const f of document.querySelectorAll("iframe"))if(/^chrome-extension/.test(f.src))f.style.setProperty("visibility","${v}")`, main).then(() => sleep(400));
      const over = await piece(); await show("hidden");
      const without = await piece(); await show("visible");
      if (over !== without) out.bad.push("it covers the film");
      await shot();
    }
    if (want.dur) { const d = await ev("return V.duration", A); if (Math.abs(d - want.dur) > 2) out.bad.push(`took a video of ${d} s`); }
    if (want.note) {
      const said = await until(() => ev("const n=document.getElementById('embed-ask');return !n.hidden&&n.getBoundingClientRect().height>30?n.innerText:''", A), 24000);     // short: it may be an ad, and it waits
      if (!said) out.bad.push("says nothing about the missing subtitles");
      await shot();
    }

    if (want.refused) {
      // it says so and offers what is left
      await ev("document.querySelector('#ea-options button').click()", A);
      const left = await until(() => ev("const n=document.getElementById('embed-ask'),b=document.querySelectorAll('#ea-options button');return !n.hidden&&b.length===2?n.innerText:''", A), 40000);
      if (!left) out.bad.push(`it doesn't say it can't hear it: ${await ev("return document.getElementById('embed-ask').innerText+'|'+document.getElementById('progress-pill').innerText", A)}`);
      out.hear = [(left || "").split("\n")[0]]; await shot("-asked");
    }
    if (want.hear && F) {
      // from second 41: the lines from there on come first, with the film playing
      await ev(FILM + "big.currentTime=41", F); await sleep(1500);
      const began = Date.now(), option = await ev("const b=document.querySelector('#ea-options button');b.click();return b.textContent", A);
      const first = await sleep(2500).then(() => shot("-asked")).then(() => until(() => ev("return SEGS.length?[SEGS[0].start,V.currentTime,document.getElementById('progress-pill').innerText]:null", A), 60000));
      out.hear = [option.slice(0, 24), first && `first lines in ${((Date.now() - began) / 1000).toFixed(1)} s, from ${first[0]} with the film at ${first[1].toFixed(0)}`];
      if (!first) out.bad.push(`heard nothing: ${await ev("return document.getElementById('embed-ask').innerText+'|'+document.getElementById('progress-pill').innerText", A)}`);
      else {
        await sleep(3500); await shot("-heard");
        // on a slow site the film is past its lines, and that has to be said
        const seen = await ev("const p=document.getElementById('progress-pill');return p.hidden||getComputedStyle(p).opacity==='0'?'':p.innerText", A);
        if (want.behind ? !/0:\d\d/.test(seen) : seen) out.bad.push(want.behind ? "it doesn't say up to where there are lines" : "its notice stays over the film");
        if (await ev(FILM + "return big.paused&&!big.ended", F)) out.bad.push("it stopped the film");
        // a jump with the page's own controls: it goes on from there
        await ev("window.__told=0;const f=fetch;window.fetch=(u,o)=>{if(/transcribe.focus/.test(String(u)))window.__told++;return f(u,o)}", A);
        await ev(FILM + "big.currentTime=4", F); await sleep(1500);
        if (await ev("return !!LIVE&&!window.__told", A)) out.bad.push("it doesn't know that the film jumped");
        await until(() => ev("return !LIVE", A), 90000);
        out.hear.push(`all in ${((Date.now() - began) / 1000).toFixed(1)} s`);
        const got = await ev("return SEGS.map(s=>[s.start,s.text])", A); out.lines = got.length;
        const good = LINES.filter((l) => got.some(([s, x]) => Math.abs(s - l.start) < 1 && /hous.* on the hill/i.test(x))).length;
        if (want.hear > 1 && got.length < want.hear) out.bad.push(`only ${got.length} lines`);
        if (want.hear === true && good < 27) out.bad.push(`only ${good} of 30 lines right: ${JSON.stringify(got.slice(0, 6))}`);
      }
    }

    // where it is: over the film and nowhere else
    const owner = find(/^chrome-extension:/);
    if (owner && F) {
      const holder = owner[1].parent, node = (await cdp("DOM.getFrameOwner", { frameId: owner[1].frameId }, holder)).result;
      const q = node && (await cdp("DOM.getBoxModel", { backendNodeId: node.backendNodeId }, holder)).result?.model.border;
      const v = await ev(FILM + "const r=big.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom,innerWidth,innerHeight,big.tagName]", F);
      if (!q) out.bad.push("the overlay isn't drawn");
      else if (holder !== F) out.bad.push("the overlay isn't in the film's frame");
      else if (v[6] === "VIDEO") {
        const [l, t, r, b] = [q[0], q[1], q[2], q[5]], off = [l - v[0], t - v[1], r - v[2], b - v[3]].map(Math.round);
        const small = v[2] - v[0] < 700 || v[3] - v[1] < 460, out_ = [-off[0], -off[1], off[2], off[3]];
        if (out_.some((x) => x < -6 || x > (small ? 260 : 6))) out.bad.push(`off the film by ${off}`);
      }
    }
    if (goal && F && out.lines >= goal && goal > 1) {
      // D: to the next line, with the focus in the page
      await ev(FILM + "big.pause();big.currentTime=2.5", F); await sleep(700);
      await ev("document.activeElement?.blur?.();window.focus()", F).catch(() => 0);
      const D = async () => {
        for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type, key: "d", code: "KeyD", text: type === "keyDown" ? "d" : undefined, windowsVirtualKeyCode: 68 }, main);
        await sleep(900);
      };
      if (want.keys) { await D(); await ev(FILM + "window.__keys=[];big.pause();big.currentTime=2.5", F); await sleep(700); }
      await D();
      const t = await ev(FILM + "return big.currentTime", F);
      if (t < 5.5 || t > 7.5) out.bad.push(`D went to ${t.toFixed(2)}, wanted 6`);
      if (want.keys && (await ev("return (window.__keys||[]).includes('d')", F))) out.bad.push("the page also got the key");
      // the line on screen is the film's
      await ev(FILM + "big.currentTime=47", F); await sleep(900);
      const cur = await ev("return CUR>=0?SEGS[CUR].text:''", A);
      if (cur !== LINES[11].text && !want.text) out.bad.push(`at 47 s it shows «${cur}»`);
      if (!page.full) await shot();
      if (want.keys) { await ev(FILM + "await big.play().catch(()=>0)", F); await sleep(600); if (await ev(FILM + "return big.paused", F)) out.bad.push("the page stops the film"); }
    }
    if (page.full && F) {
      await ev(`${DEEP}await deep(document,${JSON.stringify(page.full)})[0].requestFullscreen()`, F).catch((e) => out.bad.push(`fullscreen: ${e.message}`)); await sleep(1200);
      const o = find(/^chrome-extension:/), node = o && (await cdp("DOM.getFrameOwner", { frameId: o[1].frameId }, o[1].parent)).result;
      const q = node && (await cdp("DOM.getBoxModel", { backendNodeId: node.backendNodeId }, o[1].parent)).result?.model.border;
      const seen = o && await ev("const e=document.fullscreenElement;return [e&&e.tagName,innerWidth,innerHeight]", F);
      if (!q) out.bad.push("no overlay in fullscreen"); else if (Math.abs(q[2] - q[0] - seen[1]) > 6) out.bad.push(`in fullscreen it covers ${Math.round(q[2] - q[0])} of ${seen[1]}`);
      await ev(FILM + "big.pause();big.currentTime=47", F); await sleep(900); await shot();
      // and a word answers to the mouse
      const word = q && await ev("const e=[...document.querySelectorAll('span.t')].find(e=>e.offsetWidth>20);if(!e)return null;const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]", A);
      if (word) {
        const x = q[0] + word[0], y = q[1] + word[1];
        for (const [type, dx] of [["mouseMoved", -40], ["mouseMoved", 0], ["mousePressed", 0], ["mouseReleased", 0]]) { await cdp("Input.dispatchMouseEvent", { type, x: x + dx, y, button: type === "mouseMoved" ? "none" : "left", clickCount: 1 }, main); await sleep(200); }
        await sleep(900); await shot("-word");
        if (await ev("return document.getElementById('word-pop').hidden", A)) out.bad.push("in fullscreen a word can't be clicked");
        // the first click outside closes the word; from there on they are the film's again
        await ev(FILM + "window.__film=0;for(const t of ['pointerdown'])window.addEventListener(t,e=>{if(e.composedPath()[0]===big||big.parentElement?.contains(e.composedPath()[0]))window.__film++})", F);
        const at = [q[0] + (q[2] - q[0]) * 0.85, q[1] + 120];
        for (let i = 0; i < 2; i++) { for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) { await cdp("Input.dispatchMouseEvent", { type, x: at[0] + i, y: at[1], button: type === "mouseMoved" ? "none" : "left", clickCount: 1 }, main); await sleep(150); } await sleep(500); }
        if (!(await ev("return document.getElementById('word-pop').hidden", A))) out.bad.push("in fullscreen the word doesn't close");
        if (!(await ev("return window.__film", F))) out.bad.push("in fullscreen the film can't be clicked any more");
        await ev("await document.exitFullscreen()", F); await sleep(1200);
        const left = await ev(FILM + "const f=[...document.querySelectorAll('iframe')].find(f=>/^chrome-extension/.test(f.src));const a=f&&f.getBoundingClientRect(),b=big.getBoundingClientRect();return [!!f,f&&Math.round(Math.abs(a.left+a.width/2-b.left-b.width/2)),!!document.querySelector('[data-linguaminer-sheet]')]", F);
        if (!left[0] || left[1] > 60 || left[2]) out.bad.push(`after fullscreen: ${JSON.stringify(left)}`);
        if (!(await count())) out.bad.push("after fullscreen it has no lines");
      } else if (q) out.bad.push("no line in fullscreen");
    } else if (!page.host && !page.full && !/dialog|csp/.test(id)) {      // (a strict page has no scripts of its own)
      // the rest of the page still works
      const r = await ev("const b=document.getElementById('other');if(!b)return null;b.scrollIntoView({block:'center'});await new Promise(r=>setTimeout(r,300));const q=b.getBoundingClientRect();return [q.left+q.width/2,q.top+q.height/2]", main);
      if (r) {
        for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", { type, x: r[0], y: r[1], button: "left", clickCount: 1 }, main);
        await sleep(200); if (!(await ev("return window.__clicked||0", main))) out.bad.push("the page can't be clicked any more");
      }
    }
    if (want.next !== undefined && F) {
      const before = await ev("return SESSION?.id", A); await ev("window.scrollTo(0,0);nextEpisode()", F); await sleep(6000);
      await where(); const again = app(), n = again && await ev("return [SESSION?.id,SEGS.length]", again[0]).catch(() => null);
      if (!n || n[1] !== want.next) out.bad.push(`next episode: ${JSON.stringify(n)}, before ${before}`);
    }
  } catch (e) { out.bad.push(`bench: ${e.message.slice(0, 200)}`); } finally {
    if (!taken.size) await shot();
    out.errors = [...new Set(errors)]; hear.delete(ears); await cdp("Target.closeTarget", { targetId });
  }
  return out;
}

const queue = Object.keys(PAGES).filter((k) => PAGES[k].html && (!only.length || only.includes(k))), done = [];
await Promise.all(Array.from({ length: AT_ONCE }, async () => { while (queue.length) done.push(await visit(queue.shift())); }));
chrome.kill();
const order = Object.keys(PAGES); done.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
for (const d of done) console.log(`${d.bad.length ? (d.hard ? "hard" : "FAIL") : "ok  "} ${d.id.padEnd(28)}${String(d.lines ?? "-").padStart(3)}  ${[...d.bad, ...d.errors.map((e) => `error: ${e}`), ...(d.hear || [])].join("; ")}`);
const failed = done.filter((d) => d.bad.length && !d.hard).length;
console.log(`${done.length - done.filter((d) => d.bad.length).length} of ${done.length} right, ${failed} failed`);
process.exit(failed ? 1 : 0);
