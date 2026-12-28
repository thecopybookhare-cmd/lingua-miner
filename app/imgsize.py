"""Width and height of an image read from its header, without image libraries.

For the images asbplayer sends: without «Anchura máxima de captura», it records
the whole window (3420×2148 on a retina Mac) and compresses each frame so
slowly that the card comes out at ~2 fps even if you ask for 25. LinguaMiner
measures the image to warn about it. WebP (VP8X, VP8, VP8L), JPEG and PNG;
anything else, None.
"""
import struct


def dimensions(data: bytes) -> tuple[int, int] | None:
    """(width, height), or None if it is not an understandable image. Doesn't raise."""
    try:
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return _webp(data)
        if data[:2] == b"\xff\xd8":
            return _jpeg(data)
        if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
            w, h = struct.unpack(">II", data[16:24])
            return (w, h) if w and h else None
    except (struct.error, IndexError, ValueError):
        return None
    return None


def first_frame(data: bytes) -> bytes:
    """The first picture of an animated WebP, as a still one (ffmpeg can't read the
    animated ones). b"" if there is none; a still one, as it is."""
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP" or data[12:16] != b"VP8X":
        return data
    at = 12
    while at + 8 <= len(data):
        size = int.from_bytes(data[at + 4:at + 8], "little")
        if data[at:at + 4] == b"ANMF":
            body = b"WEBP" + data[at + 24:at + 8 + size]      # after its place and its time
            return b"RIFF" + struct.pack("<I", len(body)) + body
        at += 8 + size + (size & 1)
    return b""


def _webp(data: bytes) -> tuple[int, int] | None:
    kind = data[12:16]
    if kind == b"VP8X" and len(data) >= 30:
        # canvas: width−1 and height−1 in 24-bit little-endian, from byte 24
        w = int.from_bytes(data[24:27], "little") + 1
        h = int.from_bytes(data[27:30], "little") + 1
        return w, h
    if kind == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
        w = int.from_bytes(data[26:28], "little") & 0x3FFF
        h = int.from_bytes(data[28:30], "little") & 0x3FFF
        return (w, h) if w and h else None
    if kind == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


# The SOFs that give the size: 0xC0–0xCF except DHT (0xC4), JPG (0xC8) and DAC (0xCC)
_SOF = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def _jpeg(data: bytes) -> tuple[int, int] | None:
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:               # padding
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2                       # markers with no length
            continue
        if marker == 0xD9:               # end of the image with no SOF
            return None
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in _SOF:
            if i + 9 > len(data):
                return None
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return (w, h) if w and h else None
        i += 2 + length
    return None
