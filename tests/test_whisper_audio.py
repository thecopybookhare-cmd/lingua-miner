"""faster-whisper has to be able to read audio with the PyAV that actually gets
installed.

No test passed audio through faster-whisper, so when PyAV 19 broke
decode_audio() (issue #8) CI stayed green: it installed PyAV 19 and nobody used
it. This one decodes a real WAV with whatever CI has installed.
"""
import math
import struct
import wave

from faster_whisper import decode_audio


def test_decode_audio_works_with_installed_pyav(tmp_path):
    wav = tmp_path / "tono.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 16000)))
                               for i in range(16000)))
    audio = decode_audio(str(wav))
    assert len(audio) == 16000            # 1 s at 16 kHz, what Whisper expects
