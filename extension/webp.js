// An animated WebP out of single WebP pictures. The browser knows how to write
// one picture (canvas.convertToBlob) but not several: they are put one after
// another in the container the format describes,
// https://developers.google.com/speed/webp/docs/riff_container
//
// frames: [{ bytes: Uint8Array, ms }], all of them width × height.
function animatedWebp(frames, width, height) {
  const text = (s) => Uint8Array.from(s, (c) => c.charCodeAt(0));
  const num = (n, size) => Uint8Array.from({ length: size }, (_, i) => (n >>> (8 * i)) & 255);
  const join = (parts) => {
    const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
    let at = 0;
    for (const p of parts) { out.set(p, at); at += p.length; }
    return out;
  };
  const chunk = (name, body) =>
    join([text(name), num(body.length, 4), body, new Uint8Array(body.length % 2)]);

  // the picture itself, without the file around it (nor its metadata)
  function picture(bytes) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const keep = [];
    for (let at = 12; at + 8 <= bytes.length;) {
      const name = String.fromCharCode(...bytes.subarray(at, at + 4));
      const end = at + 8 + view.getUint32(at + 4, true);
      const next = end + ((end - at) % 2);
      if (["ALPH", "VP8 ", "VP8L"].includes(name)) keep.push(chunk(name, bytes.subarray(at + 8, end)));
      at = next;
    }
    return join(keep);
  }

  const size = join([num(width - 1, 3), num(height - 1, 3)]);
  const body = join([
    text("WEBP"),
    chunk("VP8X", join([num(2, 4), size])),             // 2: it is an animation
    chunk("ANIM", join([num(0, 4), num(0, 2)])),        // no background, forever
    ...frames.map((f) => chunk("ANMF", join([
      num(0, 6), size, num(Math.max(10, Math.round(f.ms)), 3), num(2, 1), picture(f.bytes)]))),
  ]);
  return join([text("RIFF"), num(body.length, 4), body]);
}
if (typeof module !== "undefined") module.exports = { animatedWebp };
