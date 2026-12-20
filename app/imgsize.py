"""Ancho y alto de una imagen leídos de su cabecera, sin librerías de imagen.

Para las imágenes que manda asbplayer: sin «Anchura máxima de captura», graba
la ventana entera (3420×2148 en un Mac retina) y comprime cada cuadro tan
despacio que la tarjeta sale a ~2 fps aunque pidas 25. LinguaMiner mide la
imagen para avisar. WebP (VP8X, VP8, VP8L), JPEG y PNG; lo demás, None.
"""
import struct


def dimensions(data: bytes) -> tuple[int, int] | None:
    """(ancho, alto), o None si no es una imagen que se entienda. No lanza."""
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


def _webp(data: bytes) -> tuple[int, int] | None:
    kind = data[12:16]
    if kind == b"VP8X" and len(data) >= 30:
        # lienzo: ancho−1 y alto−1 en 24 bits little-endian, desde el byte 24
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


# Los SOF que dan el tamaño: 0xC0–0xCF salvo DHT (0xC4), JPG (0xC8) y DAC (0xCC)
_SOF = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def _jpeg(data: bytes) -> tuple[int, int] | None:
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:               # relleno
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2                       # marcadores sin longitud
            continue
        if marker == 0xD9:               # fin de la imagen sin SOF
            return None
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in _SOF:
            if i + 9 > len(data):
                return None
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return (w, h) if w and h else None
        i += 2 + length
    return None
