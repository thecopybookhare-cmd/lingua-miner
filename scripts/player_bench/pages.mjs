// The pages of the bench: each one is a way in which a web player can be made. What
// is real here is the browser; the players are drawn to behave like the ones seen on
// public pages in December 2026 (see README.md).
//
// Each page: { html, frame, headers, host, expect }. `expect.lines`: how many lines the
// overlay must end up with ("all", 0, or a minimum). `click`: what the person presses
// in the page before the icon.
export const PORT = 8971;
export const at = (host, path) => `http://${host}:${PORT}${path}`;
const FILES = at("files.localhost", ""), CLOSED = at("nocors.localhost", "");
const SITE = at("site.localhost", ""), PLAYER = at("player.localhost", "");

const WORDS = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " +
  "seventeen eighteen nineteen twenty red blue green yellow black white brown silver golden purple").split(" ");
export const LINES = WORDS.map((w, i) => ({ start: 2 + 4 * i, end: 5 + 4 * i, text: `The ${w} house is on the hill.` }));
const SPANISH = LINES.map((l, i) => ({ ...l, text: `La casa ${i + 1} está en la colina y no es de ellos.` }));

const p2 = (n, k = 2) => String(n).padStart(k, "0");
const clock = (t, sep = ".") => `${p2(Math.floor(t / 3600))}:${p2(Math.floor(t / 60) % 60)}:${p2(Math.floor(t % 60))}${sep}${p2(Math.round((t % 1) * 1000), 3)}`;
const vtt = (ls) => "WEBVTT\n\n" + ls.map((l) => `${clock(l.start)} --> ${clock(l.end)}\n${l.text}\n`).join("\n");
const srt = (ls) => ls.map((l, i) => `${i + 1}\r\n${clock(l.start, ",")} --> ${clock(l.end, ",")}\r\n${l.text}\r\n`).join("\r\n");
const assTime = (t) => `${Math.floor(t / 3600)}:${p2(Math.floor(t / 60) % 60)}:${p2(Math.floor(t % 60))}.${p2(Math.round((t % 1) * 100))}`;
const ass = (ls) => "[Script Info]\nTitle: x\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" +
  "Dialogue: 0,0:00:00.50,0:00:01.50,Sign,,0,0,0,,{\\p1}m 0 0 l 100 0 100 100{\\p0}\n" +
  ls.map((l) => `Dialogue: 0,${assTime(l.start)},${assTime(l.end)},Default,,0,0,0,,{\\an8\\fs40}${l.text.replace(" is ", "\\Nis ")}`).join("\n") + "\n";
const ttml = (ls) => `<?xml version="1.0" encoding="UTF-8"?><tt xmlns="http://www.w3.org/ns/ttml" xml:lang="en"><body><div>` +
  ls.map((l) => `<p begin="${clock(l.start)}" end="${clock(l.end)}">${l.text}</p>`).join("") + "</div></body></tt>";
const json = (ls) => JSON.stringify({ captions: ls.map((l) => ({ content: l.text, startTime: l.start * 1000, duration: (l.end - l.start) * 1000 })) });
const sprites = "WEBVTT\n\n" + LINES.map((l, i) => `${clock(4 * i)} --> ${clock(4 * i + 4)}\nsprite.jpg#xywh=${160 * i},0,160,90\n`).join("\n");
const pieces = (ls) => [0, 1, 2, 3].map((k) => ls.filter((l) => l.start >= 32 * k && l.start < 32 * (k + 1)));

// the files: name -> [type, body]. The same ones on files.localhost (with CORS) and
// on nocors.localhost (without)
export const TEXTS = {
  "/en.vtt": ["text/vtt", vtt(LINES)], "/es.vtt": ["text/vtt", vtt(SPANISH)],
  "/sprites.vtt": ["text/vtt", sprites],
  "/octet.vtt": ["application/octet-stream", vtt(LINES)],
  "/en.srt": ["application/x-subrip", srt(LINES)],
  "/latin.srt": ["text/plain", Buffer.from(srt(LINES.map((l) => ({ ...l, text: l.text.replace("house", "caf\u00e9") }))), "latin1")],
  "/en.ass": ["text/plain", ass(LINES)], "/en.ttml": ["application/ttml+xml", ttml(LINES)],
  "/api/v1/track/993": ["application/json", json(LINES)],
  "/api/v1/captions/993": ["application/json", json(LINES)],
  "/once": ["text/vtt", vtt(LINES), { "cache-control": "no-store" }],
  "/master.m3u8": ["application/vnd.apple.mpegurl", `#EXTM3U
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="s",NAME="English (forced)",LANGUAGE="en",FORCED=YES,URI="forced.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="s",NAME="English",LANGUAGE="en",FORCED=NO,DEFAULT=YES,AUTOSELECT=YES,URI="subs-en.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="s",NAME="Español",LANGUAGE="es",FORCED=NO,URI="subs-es.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=400000,CODECS="avc1.42c01e,mp4a.40.2",RESOLUTION=640x360,SUBTITLES="s"
hls/film.m3u8
`],
  "/forced.m3u8": ["application/vnd.apple.mpegurl", "#EXTM3U\n#EXT-X-TARGETDURATION:130\n#EXTINF:122,\nforced.vtt\n#EXT-X-ENDLIST\n"],
  "/forced.vtt": ["text/vtt", vtt([{ start: 50, end: 52, text: "EXIT" }])],
  "/manifest.mpd": ["application/dash+xml", `<?xml version="1.0"?><MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT122S"><Period>
<AdaptationSet contentType="video" mimeType="video/mp4"><Representation id="v" bandwidth="1"><BaseURL>film.mp4</BaseURL></Representation></AdaptationSet>
<AdaptationSet contentType="text" mimeType="text/vtt" lang="es"><Representation id="es" bandwidth="1"><BaseURL>es.vtt</BaseURL></Representation></AdaptationSet>
<AdaptationSet contentType="text" mimeType="text/vtt" lang="en"><Representation id="en" bandwidth="1"><BaseURL>en.vtt</BaseURL></Representation></AdaptationSet>
</Period></MPD>`],
};
for (const [lang, ls] of [["en", LINES], ["es", SPANISH]]) {
  TEXTS[`/subs-${lang}.m3u8`] = ["application/vnd.apple.mpegurl", "#EXTM3U\n#EXT-X-TARGETDURATION:32\n#EXT-X-PLAYLIST-TYPE:VOD\n" +
    pieces(ls).map((_, k) => `#EXTINF:${k === 3 ? 26 : 32},\n${lang}-${k}.vtt\n`).join("") + "#EXT-X-ENDLIST\n"];
  pieces(ls).forEach((part, k) => { TEXTS[`/${lang}-${k}.vtt`] = ["text/vtt", vtt(part).replace("WEBVTT\n", "WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:0,LOCAL:00:00:00.000\n")]; });
}

const film = (more = "", inner = "") => `<video id="v" src="${FILES}/film.mp4" ${more}>${inner}</video>`;
const track = (src, more) => `<track src="${src}" ${more}>`;
const EN = 'kind="subtitles" srclang="en" label="English"', ES = 'kind="subtitles" srclang="es" label="Español"';
const get = (u) => `<script>fetch("${FILES}${u}").then(r=>r.text()).then(t=>{window.__read=t.length})</script>`;
// a player's own captions: a <div> over the video, moved by its clock
const DRAWN = (from) => `<div class="cap" style="position:absolute;left:0;right:0;bottom:40px;text-align:center;font-size:24px;color:#fff"></div>
<div class="time" style="position:absolute;left:8px;bottom:8px;color:#fff">0:00</div>
<script>(async()=>{const L=${from};const v=document.getElementById("v"),c=document.querySelector(".cap"),k=document.querySelector(".time");
v.addEventListener("timeupdate",()=>{const l=L.find(l=>v.currentTime>=l.start&&v.currentTime<l.end);const t=l?l.text:"";if(c.textContent!==t)c.textContent=t;k.textContent=Math.floor(v.currentTime/60)+":"+String(Math.floor(v.currentTime%60)).padStart(2,"0");});})()</script>`;
const box = (inner, css = "width:960px;height:540px") => `<div class="player" style="position:relative;background:#000;${css}">${inner}</div>`;
const frame = (src, more = "") => `<iframe src="${src}" width="960" height="540" style="border:0" ${more}></iframe>`;
const shadow = (mode, inner, name = "x-player") => `<${name}></${name}><script>document.querySelector("${name}").attachShadow({mode:"${mode}"}).innerHTML=${JSON.stringify(`<style>video{width:960px;height:540px}</style>${inner}`).replaceAll("</", "<\\/")}</script>`;
const TRACKED = film("controls crossorigin", track(`${FILES}/en.vtt`, EN));
const player = (id) => `${PLAYER}/f/${id}`;

export const PAGES = {
  // ---------- how the subtitles arrive ----------
  "track": { html: box(TRACKED), expect: { lines: "all" } },
  "track-regional": { html: box(film("controls crossorigin", track(`${FILES}/es.vtt`, ES) + track(`${FILES}/en.vtt`, 'kind="captions" srclang="en-US" label="English [CC]"'))), expect: { lines: "all" } },
  "track-no-language": { html: box(film("controls crossorigin", track(`${FILES}/en.vtt`, 'kind="subtitles" label="English"'))), expect: { lines: "all" } },
  "track-called-metadata": { html: box(film("controls crossorigin", track(`${FILES}/sprites.vtt`, 'kind="metadata" label="thumbnails" default') + track(`${FILES}/octet.vtt`, 'kind="metadata" srclang="en" label="English"'))), expect: { lines: "all" } },
  "track-31-languages": { html: box(film("controls crossorigin", ["ar", "cs", "da", "de", "fr", "it", "pt", "ru", "tr", "zh"].map((l) => track(`${FILES}/es.vtt`, `kind="subtitles" srclang="${l}" label="${l} \u202a(${l})\u202c"`)).join("") + track(`${FILES}/en.vtt`, 'kind="subtitles" srclang="en" label="English \u202a(en)\u202c"'))), expect: { lines: "all" } },
  "track-same-origin-relative": { html: box(`<video id="v" src="/film.mp4" controls>${track("/en.vtt", EN)}</video>`), expect: { lines: "all" } },
  "cues-by-script": { html: box(film()) + `<script>{const t=document.getElementById("v").addTextTrack("captions","English","eng");for(const l of ${JSON.stringify(LINES)})t.addCue(new VTTCue(l.start,l.end,l.text));}</script>`, expect: { lines: "all" } },
  // hls.js 1.7 gives its track an empty file, and puts in it the captions of the picture
  "cues-in-an-empty-file": { html: box(film("controls", track("data:,WEBVTT", 'kind="captions" srclang="en" label="English"'))) + `<script>{const t=document.querySelector("track").track;t.mode="hidden";document.querySelector("track").addEventListener("load",()=>{for(const l of ${JSON.stringify(LINES)})t.addCue(new VTTCue(l.start,l.end,l.text))})}</script>`, expect: { lines: "all" } },
  // Video.js keeps them in tracks of its own, that the browser knows nothing of
  "cues-video-js": { html: box(film()) + `<script>{const some=(...f)=>()=>Object.assign({length:f.length},f);document.querySelector(".player").player={remoteTextTracks:some(),textTracks:some({kind:"metadata",label:"segment-metadata",language:"",mode:"hidden",cues:[]},{kind:"captions",label:"CC1",language:"CC1",mode:"disabled",cues:${JSON.stringify(LINES)}.map(l=>({startTime:l.start,endTime:l.end,text:l.text}))})}}</script>`, expect: { lines: "all" } },
  "cues-a-few-and-a-file": { html: box(film()) + get("/en.vtt") + `<script>{const t=document.getElementById("v").addTextTrack("captions","","en");for(const l of ${JSON.stringify(LINES.slice(0, 3))})t.addCue(new VTTCue(l.start,l.end,l.text));}</script>`, expect: { lines: "all" } },
  "hls": { html: box(`<video id="v" controls></video>`) + `<script src="/hls.min.js"></script><script>const h=new Hls({enableWorker:false});h.loadSource("${FILES}/master.m3u8");h.attachMedia(document.getElementById("v"));</script>`, expect: { lines: "all" } },
  "dash": { html: box(film()) + get("/manifest.mpd"), expect: { lines: "all" } },
  "file-srt": { html: box(film()) + get("/en.srt"), expect: { lines: "all" } },
  "file-srt-latin": { html: box(film()) + get("/latin.srt"), expect: { lines: "all", text: "café" } },
  "file-ass": { html: box(film()) + get("/en.ass"), expect: { lines: "all" } },
  "file-ttml": { html: box(film()) + get("/en.ttml"), expect: { lines: "all" } },
  "file-json": { html: box(film()) + get("/api/v1/captions/993"), expect: { lines: "all" } },
  // nothing in its address says it has subtitles, and the extension doesn't ask again for just anything
  "file-json-no-hint": { html: box(film()) + get("/api/v1/track/993"), expect: { lines: "all", hard: true } },
  "file-not-cached": { html: box(film()) + get("/once"), expect: { lines: "all" } },
  "file-other-site-no-cors": { html: box(film("controls", "")) + `<script>fetch("${CLOSED}/en.vtt",{mode:"no-cors"})</script>`, expect: { lines: 0, note: true } },
  "drawn-only": { html: box(film() + DRAWN(JSON.stringify(LINES))), expect: { lines: 1, wait: 32000 } },
  // without subtitles, and with a voice: "Transcribe it here"
  "hear-mp4": { html: box(`<video id="v" src="${FILES}/spoken/film.mp4" controls></video>`), expect: { lines: 0, note: true, hear: true } },
  "hear-hls": { html: box(`<video id="v" controls></video>`) + `<script src="/hls.min.js"></script><script>const h=new Hls({enableWorker:false});h.loadSource("${FILES}/spoken/film.m3u8");h.attachMedia(document.getElementById("v"));</script>`, expect: { lines: 0, note: true, hear: true } },
  // here the <video> only has a beep: the voice is in the pieces that the page also asked for
  "hear-dash": { html: box(film("controls")) + get("/spoken/dash.mpd"), expect: { lines: 0, note: true, hear: true } },
  "hear-odd": { html: box(`<video id="v" controls></video>`) + `<script src="/hls.min.js"></script><script>const h=new Hls({enableWorker:false});h.loadSource("${FILES}/odd/film.m3u8");h.attachMedia(document.getElementById("v"));</script>`, expect: { lines: 0, note: true, hear: true } },
  "hear-varied": { html: box(`<video id="v" src="${FILES}/varied/film.mp4" controls></video>`), expect: { lines: 0, note: true, hear: 18 } },
  "hear-slow": { html: box(`<video id="v" src="${FILES}/slow/film.mp4" controls></video>`), expect: { lines: 0, note: true, hear: 18, behind: true } },
  "hear-refused": { html: box(`<video id="v" src="${FILES}/only/film.mp4" controls></video>`), expect: { lines: 0, note: true, refused: true } },
  "hear-iframe": { html: `<script>document.write('${frame(`${PLAYER}/f/hear-iframe'+location.search+'`)}')</script>`, frame: box(`<video id="v" src="${FILES}/spoken/film.mp4" controls></video>`), expect: { lines: 0, note: true, hear: true } },
  "none": { html: box(film("controls")), expect: { lines: 0, note: true } },
  "only-spanish": { html: box(film("controls crossorigin", track(`${FILES}/es.vtt`, ES))), expect: { lines: 0, note: true } },
  "only-thumbnails": { html: box(film("controls crossorigin", track(`${FILES}/sprites.vtt`, 'kind="metadata" label="thumbnails" default'))), expect: { lines: 0, note: true } },
  "always-protected-flag": { html: box(film("controls")) + `<script>Object.defineProperty(HTMLMediaElement.prototype,"mediaKeys",{get(){return {}}})</script>`, expect: { lines: 0, note: true } },
  "ok-ru": { host: "ok.ru", path: "/videoembed/6807033416290", html: `<div data-module="OKVideo" data-options='${JSON.stringify({ flashvars: { metadata: JSON.stringify({ movie: { title: "Film", duration: "122", subtitleTracks: [{ url: `//files.localhost:${PORT}/en.vtt`, language: "en" }] } }) } }).replaceAll("'", "&#39;")}'></div>` + box(film()), expect: { lines: "all" } },
  "ok-ru-without": { host: "ok.ru", path: "/video/6807033416291", html: `<div data-module="OKVideo" data-options='${JSON.stringify({ flashvars: { metadata: JSON.stringify({ movie: { title: "Film", duration: "122" } }) } })}'></div>` + box(film()), expect: { lines: 0, note: true } },

  // ---------- where the video is ----------
  "shadow": { html: shadow("open", TRACKED), expect: { lines: "all" } },
  "shadow-in-shadow": { html: `<x-out></x-out><script>const a=document.querySelector("x-out").attachShadow({mode:"open"});a.innerHTML="<div><x-in></x-in></div>";a.querySelector("x-in").attachShadow({mode:"open"}).innerHTML=${JSON.stringify(`<style>video{width:960px;height:540px}</style>${TRACKED}`).replaceAll("</", "<\\/")}</script>`, expect: { lines: "all" } },
  "shadow-closed": { html: shadow("closed", TRACKED), expect: { lines: 0, hard: true, overlay: true } },
  "iframe": { html: frame(player("iframe")), frame: box(TRACKED, "width:100vw;height:100vh"), expect: { lines: "all" } },
  "iframe-in-iframe": { html: frame(at("middle.localhost", "/f/iframe-middle")), frame: box(TRACKED, "width:100vw;height:100vh"), expect: { lines: "all" } },
  "iframe-middle": { frame: `<style>body{margin:0}</style><iframe src="${player("iframe-in-iframe")}" allow="autoplay; fullscreen" style="border:0;width:100vw;height:100vh"></iframe>` },
  "iframe-same-site": { html: frame(`${SITE}/f/iframe-same-site`), frame: box(TRACKED, "width:100vw;height:100vh"), expect: { lines: "all" } },
  "iframe-sandbox": { html: frame(player("iframe-sandbox"), 'sandbox="allow-scripts"'), frame: box(TRACKED, "width:100vw;height:100vh"), expect: { lines: "all", hard: true } },
  "iframe-srcdoc": { html: `<iframe width="960" height="540" style="border:0" srcdoc="${(`<style>body{margin:0}video{width:100vw;height:100vh}</style>` + TRACKED).replaceAll("&", "&amp;").replaceAll('"', "&quot;")}"></iframe>`, expect: { lines: "all" } },
  "iframe-late-video": { html: frame(player("iframe-late-video")), frame: `<button id="go" style="width:100vw;height:100vh">Play</button><script>go.onclick=()=>{document.body.innerHTML=${JSON.stringify(box(TRACKED, "width:100vw;height:100vh")).replaceAll("</", "<\\/")};document.querySelector("video").play()}</script>`, late: "#go", expect: { lines: "all" } },
  "late-video": { html: `<div id="x"></div><script>setTimeout(()=>{x.innerHTML=${JSON.stringify(box(TRACKED)).replaceAll("</", "<\\/")};document.querySelector("video").play()},5000)</script>`, expect: { lines: "all" } },
  "ad-same-element": { html: box(`<video id="v" src="${FILES}/ad.mp4" autoplay muted controls crossorigin></video>`) + `<script>v.onended=()=>{v.onended=null;v.innerHTML=${JSON.stringify(track(`${FILES}/en.vtt`, EN))};v.src="${FILES}/film.mp4";v.play()}</script>`, expect: { lines: "all", dur: 122 } },
  "ad-other-element": { html: box(`<video src="${FILES}/ad.mp4" autoplay muted loop style="position:absolute;inset:0;width:960px;height:540px;z-index:2" onplaying="setTimeout(()=>this.remove(),4000)"></video>${TRACKED}`), expect: { lines: "all", dur: 122 } },
  // Chrome paints a white sheet behind a frame that isn't as dark as its page
  "dark-page-by-meta": { html: `<meta name="color-scheme" content="dark">` + box(TRACKED), expect: { lines: "all", clear: true } },
  "dark-page-by-style": { html: `<style>:root{color-scheme:dark;background:#111}</style>` + box(TRACKED), expect: { lines: "all", clear: true } },
  "paints-its-frames": { html: `<style>iframe{background:#fff!important;color-scheme:dark!important}</style>` + box(TRACKED), expect: { lines: "all", clear: true } },
  "light-page": { html: `<meta name="color-scheme" content="light dark">` + box(TRACKED), expect: { lines: "all", clear: true } },
  "decoration": { html: `<video src="${FILES}/ad.mp4" autoplay muted loop style="width:1200px;height:300px;object-fit:cover"></video>` + box(TRACKED), expect: { lines: "all", dur: 122 } },
  "two-copies": { html: box(TRACKED) + `<video src="${FILES}/film.mp4" style="width:77px;height:43px"></video>`, expect: { lines: "all" } },
  "next-episode": { html: box(TRACKED) + `<script>window.nextEpisode=()=>{history.pushState({},"","/p/next-episode?ep=2");v.innerHTML=${JSON.stringify(track(`${FILES}/es.vtt`, ES))};v.src="${FILES}/film.mp4?2";v.play()}</script>`, expect: { lines: "all", next: 0 } },
  "small-and-scrolls": { html: `<h1>Notes</h1><p style="height:300px">Before</p>` + box(film("controls crossorigin", track(`${FILES}/en.vtt`, EN)), "width:480px;height:270px;margin-left:200px"), expect: { lines: "all" } },
  "scaled": { html: `<div style="transform:scale(.8);transform-origin:0 0">${box(TRACKED)}</div>`, expect: { lines: "all" } },
  "in-a-dialog": { html: `<dialog id="d" style="padding:0;border:0">${box(TRACKED)}</dialog><script>d.showModal()</script>`, expect: { lines: "all", hard: true } },
  "audio-only": { html: `<h1>Podcast</h1><audio id="v" src="${FILES}/film.mp4" controls crossorigin></audio>`, expect: { lines: 0, note: true } },
  "live": { html: box(`<video id="v" autoplay muted></video>`) + `<script>{const c=document.createElement("canvas");c.width=320;c.height=180;const x=c.getContext("2d");setInterval(()=>{x.fillStyle="hsl("+(Date.now()/20%360)+" 50% 40%)";x.fillRect(0,0,320,180)},100);v.srcObject=c.captureStream(10);}</script>`, expect: { says: /live broadcast|en direct[oe]/ } },
  // it says it is playing, and nothing ever comes
  "never-loads": { html: box(`<video id="v" autoplay muted></video>`) + `<script>v.src=URL.createObjectURL(new MediaSource())</script>`, expect: { says: /hasn't loaded|no ha cargado|no s'ha carregat/ } },
  // the film's subtitles are already there during the ad
  "ad-with-tracks": { html: box(`<video id="v" autoplay muted controls crossorigin src="${FILES}/ad.mp4">${track(`${FILES}/en.vtt`, EN)}</video>`) + `<script>v.onended=()=>{v.onended=null;v.src="${FILES}/film.mp4";v.play()}</script>`, expect: { lines: "all", dur: 122, wait: 20000 } },

  // ---------- what the page does ----------
  "strict-csp": { html: box(TRACKED), headers: { "content-security-policy": `default-src 'none'; style-src 'unsafe-inline'; media-src *; script-src 'self'; connect-src *; frame-src 'none'; require-trusted-types-for 'script'` }, expect: { lines: "all" } },
  "isolated": { html: box(TRACKED), headers: { "cross-origin-embedder-policy": "require-corp", "cross-origin-opener-policy": "same-origin" }, expect: { lines: "all" } },
  "plain-http": { host: "old.test", html: box(TRACKED), expect: { lines: "all" } },
  "takes-the-keys": { html: box(TRACKED) + `<script>window.__keys=[];window.addEventListener("keydown",e=>{__keys.push(e.key);if(e.key==="d")v.currentTime=100;e.stopImmediatePropagation();e.preventDefault()},true)</script>`, expect: { lines: "all", keys: true } },
  "takes-every-key-event": { html: box(TRACKED) + `<script>window.__keys=[];for(const t of ["keydown","keyup","keypress"])window.addEventListener(t,e=>{__keys.push(e.key);if(e.key==="d")v.currentTime=100;e.stopImmediatePropagation();e.preventDefault()},true)</script>`, expect: { lines: "all", keys: true, hard: true } },
  "pauses-without-focus": { html: box(TRACKED) + `<script>window.addEventListener("blur",()=>v.pause());document.addEventListener("visibilitychange",()=>v.pause())</script>`, expect: { lines: "all", keys: true } },
  "fast": { html: box(TRACKED) + `<script>v.defaultPlaybackRate=v.playbackRate=1.5</script>`, expect: { lines: "all" } },
  "fullscreen-box": { html: box(TRACKED), full: ".player", expect: { lines: "all", full: true } },
  "fullscreen-video": { html: box(TRACKED), full: "video", expect: { lines: "all", full: true } },
  "fullscreen-iframe": { html: frame(player("fullscreen-iframe"), 'allow="fullscreen; autoplay" allowfullscreen'), frame: box(TRACKED, "width:100vw;height:100vh"), full: ".player", expect: { lines: "all", full: true } },
};
// (what is transcribed is remembered: in each run, those are another film)
const RUN = Date.now();
export const url = (id) => at(PAGES[id].host || "site.localhost", (PAGES[id].path || `/p/${id}`) + (PAGES[id].expect?.hear ? `?v=${RUN}` : ""));
export function document_(id, inner) {
  const p = PAGES[id];
  return `<!doctype html><meta charset="utf-8"><title>${id} - Bench</title><style>body{margin:0;font:16px sans-serif;background:#eee}video{width:100%;height:100%}iframe{display:block}</style>` +
    (inner ? p.frame : `<header style="height:60px">Bench <input id="search" placeholder="Search"></header>${p.html}<main style="height:1800px"><button id="other" onclick="window.__clicked=(window.__clicked||0)+1">Other thing</button></main>`);
}
