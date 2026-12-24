"""Hand-built image headers for the tests: just enough for the size to be read,
without image libraries (the app doesn't have them either)."""


def _riff(chunk: bytes) -> bytes:
    body = b"WEBP" + chunk
    return b"RIFF" + len(body).to_bytes(4, "little") + body


def vp8x(w: int, h: int) -> bytes:
    """Extended WebP (asbplayer's animated one): canvas in 24 bits, minus one."""
    payload = bytes([0x12, 0, 0, 0]) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    return _riff(b"VP8X" + len(payload).to_bytes(4, "little") + payload)


def vp8(w: int, h: int) -> bytes:
    """Lossy WebP: 14 bits of width and of height after the code 9d 01 2a."""
    payload = (b"\x00\x00\x00" + b"\x9d\x01\x2a" + w.to_bytes(2, "little")
               + h.to_bytes(2, "little") + b"\x00" * 4)
    return _riff(b"VP8 " + len(payload).to_bytes(4, "little") + payload)


def vp8l(w: int, h: int) -> bytes:
    """Lossless WebP: signature 0x2f, then width−1 and height−1 in 14 bits each."""
    bits = (w - 1) | ((h - 1) << 14)
    payload = b"\x2f" + bits.to_bytes(4, "little") + b"\x00" * 4
    return _riff(b"VP8L" + len(payload).to_bytes(4, "little") + payload)


def jpeg(w: int, h: int, sof: int = 0xC0, before: bytes = b"") -> bytes:
    """JPEG with an SOF (SOF0 by default); `before`: segments that go ahead of it."""
    sof_payload = (b"\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big")
                   + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01")
    return (b"\xff\xd8" + before + bytes([0xFF, sof])
            + (len(sof_payload) + 2).to_bytes(2, "big") + sof_payload + b"\xff\xd9")


def segment(marker: int, data: bytes) -> bytes:
    """Any JPEG segment (APP1, DHT…), with its length."""
    return bytes([0xFF, marker]) + (len(data) + 2).to_bytes(2, "big") + data


def png(w: int, h: int) -> bytes:
    return (b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR"
            + w.to_bytes(4, "big") + h.to_bytes(4, "big") + b"\x08\x06\x00\x00\x00" + b"\x00" * 4)
