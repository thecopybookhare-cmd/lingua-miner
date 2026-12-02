"""El tamaño de las imágenes que manda asbplayer, leído de la cabecera.

Prueba real (dic-2026): sin «Anchura máxima de captura», asbplayer graba la
ventana entera en retina (3420×2148) y comprime cada cuadro a 0,45 s, así
que la tarjeta sale a ~2 fps aunque pidas 25. LinguaMiner lo mide para avisar.
"""
import random

from app import imgsize
from tests import imgbytes


def test_webp_animated_size():
    assert imgsize.dimensions(imgbytes.vp8x(3420, 2148)) == (3420, 2148)


def test_webp_lossy_size():
    assert imgsize.dimensions(imgbytes.vp8(420, 264)) == (420, 264)


def test_webp_lossless_size():
    assert imgsize.dimensions(imgbytes.vp8l(640, 402)) == (640, 402)


def test_jpeg_size():
    assert imgsize.dimensions(imgbytes.jpeg(1280, 720)) == (1280, 720)
    # progresivo (SOF2), detrás de un APP1 (EXIF) y de una tabla de Huffman
    # (DHT, 0xC4: tiene número de SOF y no lo es)
    data = imgbytes.jpeg(1280, 720, sof=0xC2,
                         before=imgbytes.segment(0xE1, b"Exif\x00\x00" + b"\x00" * 40)
                         + imgbytes.segment(0xC4, b"\x00" * 20))
    assert imgsize.dimensions(data) == (1280, 720)


def test_png_size():
    assert imgsize.dimensions(imgbytes.png(800, 600)) == (800, 600)


def test_broken_data_is_none():
    rnd = random.Random(7)
    for data in (b"", b"RIFF", b"JPG", bytes(rnd.randrange(256) for _ in range(64)),
                 imgbytes.jpeg(1280, 720)[:6], imgbytes.vp8x(3420, 2148)[:20],
                 b"RIFF\x00\x00\x00\x00WEBPVP8 \x04\x00\x00\x00\x00\x00\x00\x00"):
        assert imgsize.dimensions(data) is None, data
