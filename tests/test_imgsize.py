"""The size of the images asbplayer sends, read from the header.

Real test (Dec 2026): without "Max screenshot width", asbplayer records the
whole retina window (3420×2148) and compresses each frame in 0.45 s, so the card
comes out at ~2 fps even if you ask for 25. LinguaMiner measures it to warn.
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
    # progressive (SOF2), behind an APP1 (EXIF) and a Huffman table (DHT, 0xC4: it
    # has an SOF number and isn't one)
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
