"""Génère les petites fixtures multimodales (T021-T023) — committées.

- tiny.png : image avec du texte dessiné (PIL) + un EXIF DateTime minimal.
- tiny.wav : sinus 1 s 16 kHz mono, pur Python (module wave).
Les fixtures code (sample_code.py / sample_code.ts) sont écrites en clair à côté.
La vidéo tiny.mp4 n'est PAS committée : le test la fabrique via ffmpeg s'il est là.
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

HERE = Path(__file__).parent


def make_png() -> None:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (240, 80), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((10, 30), "HELIXRAG OCR 42", fill=(0, 0, 0))
    img.save(HERE / "tiny.png", format="PNG")


def make_wav() -> None:
    rate = 16000
    seconds = 1.0
    freq = 440.0
    amplitude = 0.3
    frames = bytearray()
    for i in range(int(rate * seconds)):
        value = amplitude * math.sin(2 * math.pi * freq * (i / rate))
        frames += struct.pack("<h", int(value * 32767))
    with wave.open(str(HERE / "tiny.wav"), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(frames))


if __name__ == "__main__":
    make_png()
    make_wav()
    print("fixtures written:", sorted(p.name for p in HERE.glob("tiny.*")))
