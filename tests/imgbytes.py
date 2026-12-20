"""Cabeceras de imagen armadas a mano para las pruebas: lo justo para que se
lea el tamaño, sin librerías de imagen (la app tampoco las tiene)."""


def _riff(chunk: bytes) -> bytes:
    body = b"WEBP" + chunk
    return b"RIFF" + len(body).to_bytes(4, "little") + body


def vp8x(w: int, h: int) -> bytes:
    """WebP extendido (el animado de asbplayer): lienzo en 24 bits, menos uno."""
    payload = bytes([0x12, 0, 0, 0]) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    return _riff(b"VP8X" + len(payload).to_bytes(4, "little") + payload)


def vp8(w: int, h: int) -> bytes:
    """WebP con pérdida: 14 bits de ancho y de alto tras el código 9d 01 2a."""
    payload = (b"\x00\x00\x00" + b"\x9d\x01\x2a" + w.to_bytes(2, "little")
               + h.to_bytes(2, "little") + b"\x00" * 4)
    return _riff(b"VP8 " + len(payload).to_bytes(4, "little") + payload)


def vp8l(w: int, h: int) -> bytes:
    """WebP sin pérdida: firma 0x2f, después ancho−1 y alto−1 en 14 bits cada uno."""
    bits = (w - 1) | ((h - 1) << 14)
    payload = b"\x2f" + bits.to_bytes(4, "little") + b"\x00" * 4
    return _riff(b"VP8L" + len(payload).to_bytes(4, "little") + payload)


def jpeg(w: int, h: int, sof: int = 0xC0, before: bytes = b"") -> bytes:
    """JPEG con un SOF (SOF0 por defecto); `before`: segmentos que van antes."""
    sof_payload = (b"\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big")
                   + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01")
    return (b"\xff\xd8" + before + bytes([0xFF, sof])
            + (len(sof_payload) + 2).to_bytes(2, "big") + sof_payload + b"\xff\xd9")


def segment(marker: int, data: bytes) -> bytes:
    """Un segmento JPEG cualquiera (APP1, DHT…), con su longitud."""
    return bytes([0xFF, marker]) + (len(data) + 2).to_bytes(2, "big") + data


def png(w: int, h: int) -> bytes:
    return (b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR"
            + w.to_bytes(4, "big") + h.to_bytes(4, "big") + b"\x08\x06\x00\x00\x00" + b"\x00" * 4)
