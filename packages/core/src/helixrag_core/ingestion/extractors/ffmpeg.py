"""Utilitaires ffmpeg partagés (audio.py, video.py) — R5.

ffmpeg est un binaire SYSTÈME (installé hors Python) : sa présence est vérifiée via
`shutil.which`, sinon une `AppError` claire est levée. Toutes les invocations passent
par `asyncio.create_subprocess_exec` (jamais de shell) sur des fichiers temporaires
nettoyés en fin d'appel.
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from contextlib import suppress
from pathlib import Path

from helixrag_core.errors import AppError

_FFMPEG_MISSING = (
    "ffmpeg introuvable : installez-le et assurez-vous qu'il est dans le PATH "
    "(l'ingestion audio/vidéo en dépend)."
)


def ffmpeg_path() -> str:
    """Chemin de ffmpeg ou AppError si absent du PATH."""
    path = shutil.which("ffmpeg")
    if path is None:
        raise AppError(_FFMPEG_MISSING)
    return path


async def _run(args: list[str]) -> tuple[int, bytes]:
    """Exécute ffmpeg ; retourne (code, stderr). Ne lève pas sur code != 0."""
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    return proc.returncode or 0, stderr


async def to_wav_16k_mono(data: bytes, suffix: str = ".bin") -> bytes | None:
    """Convertit un média (audio ou vidéo) en WAV 16 kHz mono PCM.

    Retourne les octets WAV, ou None si le média ne contient aucune piste audio
    (vidéo muette) — l'appelant décide alors de continuer avec un avertissement.
    """
    ffmpeg = ffmpeg_path()
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"in{suffix}"
        dst = Path(tmp) / "out.wav"
        src.write_bytes(data)
        code, stderr = await _run(
            [
                ffmpeg, "-hide_banner", "-nostdin", "-y",
                "-i", str(src),
                "-vn",  # ignore toute piste vidéo
                "-ac", "1", "-ar", "16000",
                "-f", "wav", "-acodec", "pcm_s16le",
                str(dst),
            ]
        )
        if code != 0 or not dst.exists() or dst.stat().st_size == 0:
            if _no_audio_stream(stderr):
                return None
            raise AppError(
                "Échec de la conversion audio ffmpeg : "
                + _tail(stderr)
            )
        return dst.read_bytes()


def _no_audio_stream(stderr: bytes) -> bool:
    text = stderr.decode("utf-8", errors="replace").lower()
    return (
        "does not contain any stream" in text
        or "output file does not contain any stream" in text
        or "stream map '0:a' matches no streams" in text
    )


def _tail(stderr: bytes, limit: int = 500) -> str:
    text = stderr.decode("utf-8", errors="replace").strip()
    return text[-limit:]


async def extract_keyframes(
    data: bytes,
    suffix: str,
    *,
    scene_threshold: float = 0.3,
    floor_seconds: float = 60.0,
) -> list[tuple[float, bytes]]:
    """Extrait les images-clés d'une vidéo avec leur timecode (R5).

    Détection de scène (`select='gt(scene,seuil)'`) + un plancher d'une image toutes
    les `floor_seconds`. Retourne une liste (timecode_secondes, png_bytes) triée par
    temps, sans doublon de timecode. Fichier temporaire par frame, tout nettoyé.
    """
    ffmpeg = ffmpeg_path()
    select = (
        f"select='gt(scene\\,{scene_threshold})+isnan(prev_selected_t)"
        f"+gte(t-prev_selected_t\\,{floor_seconds})'"
    )
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"in{suffix}"
        src.write_bytes(data)
        pattern = str(Path(tmp) / "frame_%05d.png")
        # -frame_pts + -fps_mode vfr : le nom de fichier n'aide pas au timecode ; on
        # lit les timecodes via showinfo (pts_time) sur stderr, aligné par ordre.
        code, stderr = await _run(
            [
                ffmpeg, "-hide_banner", "-nostdin", "-y",
                "-i", str(src),
                "-vf", f"{select},showinfo",
                "-fps_mode", "vfr",
                "-vsync", "vfr",
                pattern,
            ]
        )
        if code != 0:
            # Pas de piste vidéo exploitable → aucune keyframe (l'appelant avertit).
            return []
        timecodes = _parse_showinfo_pts(stderr)
        frames = sorted(Path(tmp).glob("frame_*.png"))
        out: list[tuple[float, bytes]] = []
        seen: set[float] = set()
        for idx, frame in enumerate(frames):
            t = timecodes[idx] if idx < len(timecodes) else float(idx) * floor_seconds
            t = round(t, 3)
            if t in seen:
                continue
            seen.add(t)
            with suppress(OSError):
                out.append((t, frame.read_bytes()))
        return out


def _parse_showinfo_pts(stderr: bytes) -> list[float]:
    """Lit les `pts_time:<x>` émis par le filtre showinfo (un par frame gardée)."""
    text = stderr.decode("utf-8", errors="replace")
    times: list[float] = []
    for line in text.splitlines():
        marker = "pts_time:"
        pos = line.find(marker)
        if pos == -1:
            continue
        rest = line[pos + len(marker):]
        token = rest.split()[0] if rest.split() else ""
        with suppress(ValueError):
            times.append(float(token))
    return times
