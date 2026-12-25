// node server.mjs <folder with film.mp4, ad.mp4 and hls/> : serves the bench
import http from "http"; import fs from "fs"; import path from "path"; import { fileURLToPath } from "url";
import { PAGES, PORT, TEXTS, document_ } from "./pages.mjs";
const HERE = path.dirname(fileURLToPath(import.meta.url)), MEDIA = process.argv[2];
const HLS = path.join(HERE, "../../static/vendor/hls.min.js");
const TYPE = { ".mp4": "video/mp4", ".m4s": "video/mp4", ".m3u8": "application/vnd.apple.mpegurl", ".js": "text/javascript" };
http.createServer((q, r) => {
  const u = new URL(q.url, "http://x"), host = q.headers.host.split(":")[0], p = u.pathname;
  const cors = host === "nocors.localhost" ? {} : { "access-control-allow-origin": "*", "cross-origin-resource-policy": "cross-origin" };
  const send = (code, type, body, more = {}) => { r.writeHead(code, { "content-type": type, ...cors, ...more }); r.end(body); };
  if (TEXTS[p]) return send(200, TEXTS[p][0], TEXTS[p][1], TEXTS[p][2]);
  const own = Object.keys(PAGES).find((k) => PAGES[k].path === p) || (/^\/p\/([\w-]+)$/.exec(p) || [])[1];
  if (own && PAGES[own]?.html) return send(200, "text/html; charset=utf-8", document_(own, false), PAGES[own].headers);
  const inner = (/^\/f\/([\w-]+)$/.exec(p) || [])[1];
  if (inner && PAGES[inner]?.frame) return send(200, "text/html; charset=utf-8", document_(inner, true));
  // a site that only gives its film to a <video>
  if (p === "/only/film.mp4" && q.headers["sec-fetch-dest"] !== "video") return send(403, "text/plain", "no");
  // a site that delivers it hardly faster than it lasts (all of it in 50 s), and thinks before each request from the start
  const slow = p === "/slow/film.mp4" && q.headers["sec-fetch-dest"] !== "video";
  // the spoken film with pieces whose name says nothing
  if (p === "/odd/film.m3u8") return send(200, TYPE[".m3u8"], fs.readFileSync(path.join(MEDIA, "spoken/film.m3u8"), "utf8").replace(/s(\d+)\.m4s/g, "piece-$1").replace("init.mp4", "start"));
  const odd = (/^\/odd\/(?:piece-(\d+)|start)$/.exec(p));
  const file = p === "/slow/film.mp4" ? path.join(MEDIA, "varied/film.mp4") : odd ? path.join(MEDIA, "spoken", odd[1] ? `s${odd[1]}.m4s` : "init.mp4") : p === "/only/film.mp4" ? path.join(MEDIA, "spoken/film.mp4") : p === "/hls.min.js" ? HLS : path.join(MEDIA, path.normalize(p));
  if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) return send(404, "text/plain", "no");
  const size = fs.statSync(file).size, m = /bytes=(\d+)-(\d*)/.exec(q.headers.range || ""), type = TYPE[path.extname(file)] || "application/octet-stream";
  if (!m && !slow) return send(200, type, fs.readFileSync(file), { "accept-ranges": "bytes" });
  const from = m ? +m[1] : 0, to = m && m[2] ? Math.min(+m[2], size - 1) : size - 1;
  r.writeHead(m ? 206 : 200, { "content-type": type, ...cors, "accept-ranges": "bytes", "content-range": `bytes ${from}-${to}/${size}`, "content-length": to - from + 1 });
  if (slow) {
    let at = from; const all = fs.readFileSync(file), begin = Date.now() + (from ? 700 : 3000);
    const drip = setInterval(() => {
      if (Date.now() < begin) return;
      const n = Math.min(at + Math.ceil(size / 500), to + 1); r.write(all.subarray(at, n)); at = n;
      if (at > to) { clearInterval(drip); r.end(); }
    }, 100);
    r.on("close", () => clearInterval(drip)); return;
  }
  fs.createReadStream(file, { start: from, end: to }).pipe(r);
}).listen(PORT, "127.0.0.1", () => console.log(`${Object.keys(PAGES).length} pages on ${PORT}`));
