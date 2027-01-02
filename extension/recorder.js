// The LinguaMiner extension: records one line of the tab, for a card, or a bit of its
// sound, to put the subtitles on time (without crop: no picture).
//
// A page nobody sees (chrome.offscreen), because Chrome doesn't let the service
// worker record. It exists only while a line is being recorded, a few seconds,
// after pressing the card key. What comes out goes to the LinguaMiner app on
// this computer and nowhere else.
const WIDTH = 420;                 // the image of a card, if the app doesn't say another (its Settings)
const MOST = 1280;
const FRAME_MS = 80;               // 12 a second: with 25, a card weighed over 1 MB
const IMAGE_MS = 6000;             // a longer line keeps its first seconds
const MAX_MS = 45000;              // if nobody stops it, it stops itself

let rec = null;

async function open({ streamId, crop }) {
  if (rec) stop();
  const width = Math.min(MOST, (crop && Number(crop.width)) || WIDTH);
  const big = width > 720;         // the whole tab has to come bigger, and that is more work
  const tab = { chromeMediaSource: "tab", chromeMediaSourceId: streamId };
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { mandatory: tab },
    video: crop ? { mandatory: { ...tab, maxWidth: big ? 1920 : 1280, maxHeight: big ? 1080 : 720, maxFrameRate: 25 } } : false,
  });
  const r = rec = { stream, chunks: [], frames: [], at: 0, crop, most: width };
  r.timer = setTimeout(() => { if (rec === r) stop(); }, MAX_MS);
  // Chrome silences the tab while it is being recorded: it is heard from here
  r.speaker = new AudioContext();
  r.speaker.createMediaStreamSource(stream).connect(r.speaker.destination);
  r.audio = new MediaRecorder(new MediaStream(stream.getAudioTracks()),
    { mimeType: "audio/webm;codecs=opus", audioBitsPerSecond: 128000 });
  r.audio.ondataavailable = (e) => { if (e.data.size) r.chunks.push(e.data); };
  await new Promise((ok, no) => { r.audio.onstart = ok; r.audio.onerror = no; r.audio.start(); });
  r.at = Date.now();
  if (crop) pictures(r).catch(() => {});     // without image, the card still has its sound
  return { at: r.at };
}

// Where the video is in the frame. Chrome fits the tab into the size of the
// recording, with black bars if its shape is another; crop says where the video is
// in the tab, from 0 to 1, and the shape of the tab.
function cut(W, H, crop) {
  const w = Math.min(W, H * crop.ratio), h = Math.min(H, W / crop.ratio);
  return { x: (W - w) / 2 + crop.x * w, y: (H - h) / 2 + crop.y * h, w: crop.w * w, h: crop.h * h };
}

// only the video, without the bars around it, at the size of a card
async function pictures(r) {
  const reader = new MediaStreamTrackProcessor({ track: r.stream.getVideoTracks()[0] })
    .readable.getReader();
  let last = -FRAME_MS;
  for (;;) {
    const { value: frame, done } = await reader.read();
    if (done) return;
    const t = Date.now() - r.at;
    // past what the image can show, only the sound matters
    if (t - last < FRAME_MS - 6 || t > IMAGE_MS + 6000) { frame.close(); continue; }
    last = t;
    const b = cut(frame.displayWidth, frame.displayHeight, r.crop);
    if (!r.width) {
      r.width = Math.min(r.most, Math.round(b.w));
      r.height = Math.max(1, Math.round((r.width * b.h) / b.w));
    }
    const canvas = new OffscreenCanvas(r.width, r.height);
    canvas.getContext("2d", { alpha: false })
      .drawImage(frame, b.x, b.y, b.w, b.h, 0, 0, r.width, r.height);
    frame.close();
    // without waiting for it: the next frame would be lost
    r.frames.push({ t, blob: canvas.convertToBlob({ type: "image/webp", quality: 0.7 }) });
  }
}

function stop() {
  const r = rec;
  rec = null;
  if (!r) return null;
  clearTimeout(r.timer);
  if (r.audio && r.audio.state !== "inactive") r.audio.stop();
  r.stream.getTracks().forEach((t) => t.stop());
  if (r.speaker) r.speaker.close().catch(() => {});
  return r;
}

const base64 = (blob) => new Promise((ok, no) => {
  const f = new FileReader();
  f.onload = () => ok(String(f.result).split(",")[1] || "");
  f.onerror = no;
  f.readAsDataURL(blob);
});

// from, until: the line within the recording, in seconds
async function close({ from, until, cancel }) {
  const r = rec;
  if (!r) return { error: "not-recording" };
  const ended = new Promise((ok) => { r.audio.onstop = ok; });
  stop();
  if (cancel) return { cancelled: true };
  await ended;
  const sound = new Blob(r.chunks, { type: "audio/webm" });
  return { audio: await base64(sound), image: await image(r, from * 1000, until * 1000) };
}

async function image(r, from, until) {
  const to = Math.min(until, from + IMAGE_MS);
  // a still scene sends few frames: the one before the line is the one on screen
  const before = r.frames.filter((f) => f.t <= from).pop();
  const during = r.frames.filter((f) => f.t > from && f.t < to);
  const list = [...(before ? [{ ...before, t: from }] : []), ...during];
  if (!list.length) return "";
  const frames = await Promise.all(list.map(async (f, i) => ({
    ms: (i + 1 < list.length ? list[i + 1].t : to) - f.t,
    bytes: new Uint8Array(await (await f.blob).arrayBuffer()) })));
  return base64(new Blob([animatedWebp(frames, r.width, r.height)]));
}

// The show's page keeps this open while it records. If it is closed or loads again,
// nobody will come for the line, and until this ends Chrome doesn't let that tab be
// recorded again.
chrome.runtime.onConnect.addListener((port) => port.onDisconnect.addListener(() => {
  stop();
  chrome.runtime.sendMessage({ dest: "background", type: "left" }).catch(() => {});
}));

chrome.runtime.onMessage.addListener((m, _sender, reply) => {
  if (!m || m.dest !== "recorder") return;
  (m.type === "open" ? open(m) : close(m))
    .then(reply, (e) => { stop(); reply({ error: String((e && e.message) || e) }); });
  return true;
});
