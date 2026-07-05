"""Extracteurs multimodaux (T021-T023) + code — US2.

- image.py : PIL + EXIF + OCR + embedding SigLIP 768d propagé jusqu'au Chunk.
- audio.py : normalisation ffmpeg → transcription diarisée horodatée → chunks av.
- video.py : piste audio + keyframes OCR horodatées entrelacées (skip si pas de ffmpeg).
- code.py : découpe par symbole via tree-sitter, jamais coupée par le chunker.
- base.py : registre des nouvelles extensions + UnsupportedFormatError sur l'inconnu.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.errors import UnsupportedFormatError
from helixrag_core.ingestion import indexer
from helixrag_core.ingestion.chunker import chunk_ir
from helixrag_core.ingestion.extractors.base import doc_type_for, get_extractor
from helixrag_core.ir import CodeBlock, ImageBlock, TranscriptSegment
from helixrag_core.ml.client import FakeMLClient
from helixrag_core.models import Document, DocumentVersion
from helixrag_core.models.document import (
    IMAGE_EMBEDDING_DIM,
    Chunk,
    ChunkKind,
    DocType,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"
_HAS_FFMPEG = shutil.which("ffmpeg") is not None


@pytest.fixture
def ml() -> FakeMLClient:
    return FakeMLClient()


# ── Registre (base.py) ────────────────────────────────────────────────────────


def test_doc_type_for_multimodal_extensions() -> None:
    assert doc_type_for("photo.png") == DocType.IMAGE
    assert doc_type_for("photo.jpeg") == DocType.IMAGE
    assert doc_type_for("clip.webp") == DocType.IMAGE
    assert doc_type_for("meeting.wav") == DocType.AUDIO
    assert doc_type_for("meeting.m4a") == DocType.AUDIO
    assert doc_type_for("demo.mp4") == DocType.VIDEO
    assert doc_type_for("demo.mkv") == DocType.VIDEO
    assert doc_type_for("main.ts") == DocType.CODE
    assert doc_type_for("main.cs") == DocType.CODE


def test_get_extractor_resolves_multimodal_families() -> None:
    from helixrag_core.ingestion.extractors.audio import AudioExtractor
    from helixrag_core.ingestion.extractors.code import CodeExtractor
    from helixrag_core.ingestion.extractors.image import ImageExtractor
    from helixrag_core.ingestion.extractors.video import VideoExtractor

    assert isinstance(get_extractor("a.png"), ImageExtractor)
    assert isinstance(get_extractor("a.mp3"), AudioExtractor)
    assert isinstance(get_extractor("a.mp4"), VideoExtractor)
    assert isinstance(get_extractor("a.py"), CodeExtractor)


def test_unknown_extension_still_rejected() -> None:
    with pytest.raises(UnsupportedFormatError):
        get_extractor("archive.zip")


# ── Image (T021) ──────────────────────────────────────────────────────────────


async def test_image_extractor_produces_ocr_and_vector(ml: FakeMLClient) -> None:
    data = (FIXTURES / "tiny.png").read_bytes()
    ir = await get_extractor("tiny.png").extract(data, "tiny.png", ml=ml)

    images = [b for b in ir.blocks if isinstance(b, ImageBlock)]
    assert len(images) == 1
    block = images[0]
    assert block.ocr_text and "OCR" in block.ocr_text
    assert block.alt_text is None  # la description vision est une enrichissement 004
    assert block.image_vector is not None
    assert len(block.image_vector) == IMAGE_EMBEDDING_DIM  # SigLIP 768d
    # Métadonnées : mime + dimensions dans extra.
    assert ir.metadata.mime_type == "image/png"
    assert ir.metadata.extra["width"] == 240
    assert ir.metadata.extra["height"] == 80


async def test_image_chunk_carries_image_vector(ml: FakeMLClient) -> None:
    data = (FIXTURES / "tiny.png").read_bytes()
    ir = await get_extractor("tiny.png").extract(data, "tiny.png", ml=ml)
    drafts = chunk_ir(ir)

    assert len(drafts) == 1
    draft = drafts[0]
    assert draft.kind == ChunkKind.IMAGE
    assert draft.image_vector is not None
    assert len(draft.image_vector) == IMAGE_EMBEDDING_DIM


async def test_image_vector_reaches_chunk_image_embedding(
    session: AsyncSession, ml: FakeMLClient
) -> None:
    """Intégration indexer sur SQLite : le vecteur SigLIP atterrit dans le Chunk."""
    data = (FIXTURES / "tiny.png").read_bytes()
    ir = await get_extractor("tiny.png").extract(data, "tiny.png", ml=ml)
    drafts = chunk_ir(ir)

    doc = Document(content_hash="c" * 64, title="tiny", doc_type=DocType.IMAGE)
    session.add(doc)
    await session.flush()
    version = DocumentVersion(
        document_id=doc.id,
        version_no=1,
        content_hash="c" * 64,
        blob_key="k",
        is_current=False,
    )
    session.add(version)
    await session.flush()

    count = await indexer.index_version(
        session, ml, document_id=doc.id, version=version, drafts=drafts
    )
    await session.commit()
    assert count == 1

    chunk = await session.scalar(select(Chunk).where(Chunk.version_id == version.id))
    assert chunk is not None
    assert chunk.kind == ChunkKind.IMAGE
    # Texte embedé en BGE-M3 (1024d) ET vecteur visuel SigLIP (768d) présents.
    assert chunk.embedding is not None
    assert chunk.image_embedding is not None
    assert len(chunk.image_embedding) == IMAGE_EMBEDDING_DIM
    assert chunk.image_embedding == pytest.approx(drafts[0].image_vector)


async def test_image_unreadable_raises(ml: FakeMLClient) -> None:
    from helixrag_core.errors import AppError

    with pytest.raises(AppError):
        await get_extractor("bad.png").extract(b"not an image", "bad.png", ml=ml)


# ── Audio (T022) ──────────────────────────────────────────────────────────────


@pytest.mark.skipif(not _HAS_FFMPEG, reason="ffmpeg requis pour la conversion audio")
async def test_audio_extractor_transcribes_with_speakers(ml: FakeMLClient) -> None:
    data = (FIXTURES / "tiny.wav").read_bytes()
    ir = await get_extractor("tiny.wav").extract(data, "tiny.wav", ml=ml)

    segments = [b for b in ir.blocks if isinstance(b, TranscriptSegment)]
    assert len(segments) == 2
    # Horodatage croissant + locuteurs distincts propagés.
    assert segments[0].t0 == 0.0 and segments[0].t1 > 0
    assert segments[0].speaker == "SPEAKER_00"
    assert segments[1].speaker == "SPEAKER_01"
    assert ir.metadata.duration_seconds == 10.0
    assert not ir.warnings  # parole détectée → aucun avertissement


@pytest.mark.skipif(not _HAS_FFMPEG, reason="ffmpeg requis pour la conversion audio")
async def test_audio_chunks_are_av_with_timecodes(ml: FakeMLClient) -> None:
    data = (FIXTURES / "tiny.wav").read_bytes()
    ir = await get_extractor("tiny.wav").extract(data, "tiny.wav", ml=ml)
    drafts = chunk_ir(ir)

    assert drafts and all(d.kind == ChunkKind.AV for d in drafts)
    first = drafts[0]
    assert first.t0 == 0.0
    assert first.t1 is not None and first.t1 > first.t0
    assert "SPEAKER_00" in first.text  # locuteur préfixé dans le texte du passage


async def test_audio_without_speech_warns_not_fails(
    ml: FakeMLClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un média sans piste audio → avertissement, jamais d'échec (edge case spec)."""
    from helixrag_core.ingestion.extractors import audio as audio_mod

    async def fake_to_wav(data: bytes, suffix: str = ".bin") -> bytes | None:
        return None  # simule l'absence de piste audio (ffmpeg → aucune sortie)

    monkeypatch.setattr(audio_mod, "to_wav_16k_mono", fake_to_wav)

    ir = await get_extractor("silent.wav").extract(b"fake", "silent.wav", ml=ml)

    assert not [b for b in ir.blocks if isinstance(b, TranscriptSegment)]
    assert ir.warnings and any("aucune parole" in w for w in ir.warnings)


# ── Vidéo (T023) ──────────────────────────────────────────────────────────────


@pytest.fixture
def tiny_mp4(tmp_path: Path) -> bytes:
    """Fabrique une courte vidéo avec piste audio via ffmpeg (non committée)."""
    out = tmp_path / "tiny.mp4"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostdin", "-y",
            "-f", "lavfi", "-i", "testsrc=size=160x120:rate=5:duration=3",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
            "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac",
            "-shortest", str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out.read_bytes()


@pytest.mark.skipif(not _HAS_FFMPEG, reason="ffmpeg requis pour fabriquer/lire la vidéo")
async def test_video_interleaves_transcript_and_keyframes(
    ml: FakeMLClient, tiny_mp4: bytes
) -> None:
    ir = await get_extractor("tiny.mp4").extract(tiny_mp4, "tiny.mp4", ml=ml)

    transcripts = [b for b in ir.blocks if isinstance(b, TranscriptSegment)]
    images = [b for b in ir.blocks if isinstance(b, ImageBlock)]
    assert transcripts, "aucune transcription issue de la piste audio"
    assert images, "aucune keyframe extraite"

    # Chaque keyframe est horodatée + OCRisée + porte un vecteur visuel.
    for img in images:
        assert img.t0 is not None
        assert img.ocr_text and "OCR" in img.ocr_text
        assert img.image_vector is not None
        assert len(img.image_vector) == IMAGE_EMBEDDING_DIM

    # Blocs ordonnés par temps de début (transcript + images entrelacés).
    starts = [getattr(b, "t0", 0.0) or 0.0 for b in ir.blocks]
    assert starts == sorted(starts)


@pytest.mark.skipif(not _HAS_FFMPEG, reason="ffmpeg requis pour fabriquer/lire la vidéo")
async def test_video_chunks_are_av_and_image(ml: FakeMLClient, tiny_mp4: bytes) -> None:
    ir = await get_extractor("tiny.mp4").extract(tiny_mp4, "tiny.mp4", ml=ml)
    drafts = chunk_ir(ir)
    kinds = {d.kind for d in drafts}
    assert ChunkKind.AV in kinds
    assert ChunkKind.IMAGE in kinds


# ── Code (T027 support / US2) ─────────────────────────────────────────────────


async def test_code_python_splits_by_symbol(ml: FakeMLClient) -> None:
    data = (FIXTURES / "sample_code.py").read_bytes()
    ir = await get_extractor("sample_code.py").extract(data, "sample_code.py", ml=ml)

    blocks = [b for b in ir.blocks if isinstance(b, CodeBlock)]
    symbols = [b.symbol for b in blocks]
    assert "add" in symbols
    assert "greet" in symbols
    assert "Calculator" in symbols
    # Header : imports de tête regroupés dans un premier bloc sans symbole.
    assert symbols[0] is None
    assert "import os" in blocks[0].text
    # Chaque bloc porte le langage et le chemin.
    for block in blocks:
        assert block.language == "python"
        assert block.path == "sample_code.py"
    # La méthode reste DANS le corps de la classe (pas de bloc « add » dupliqué).
    calc = next(b for b in blocks if b.symbol == "Calculator")
    assert "def add(self" in calc.text


async def test_code_typescript_splits_by_symbol(ml: FakeMLClient) -> None:
    data = (FIXTURES / "sample_code.ts").read_bytes()
    ir = await get_extractor("sample_code.ts").extract(data, "sample_code.ts", ml=ml)

    blocks = [b for b in ir.blocks if isinstance(b, CodeBlock)]
    symbols = [b.symbol for b in blocks]
    assert "loadConfig" in symbols
    assert "Counter" in symbols
    # L'export reste dans le texte du bloc.
    fn = next(b for b in blocks if b.symbol == "loadConfig")
    assert fn.text.startswith("export function")


async def test_code_chunks_never_split(ml: FakeMLClient) -> None:
    data = (FIXTURES / "sample_code.py").read_bytes()
    ir = await get_extractor("sample_code.py").extract(data, "sample_code.py", ml=ml)
    code_blocks = [b for b in ir.blocks if isinstance(b, CodeBlock)]
    drafts = chunk_ir(ir)

    # Un chunk CODE par bloc de code — jamais fusionné ni coupé.
    code_drafts = [d for d in drafts if d.kind == ChunkKind.CODE]
    assert len(code_drafts) == len(code_blocks)


async def test_code_unknown_language_falls_back_to_whole_file(ml: FakeMLClient) -> None:
    """Extension code non mappée → un seul bloc du fichier entier (langage None)."""
    from helixrag_core.ingestion.extractors.code import CodeExtractor

    source = b"section .text\nglobal _start\n_start:\n  mov eax, 1\n"
    # .asm n'est pas dans le mapping tree-sitter → repli fichier entier, sans langage.
    ir = await CodeExtractor().extract(source, "boot.asm", ml=ml)
    blocks = [b for b in ir.blocks if isinstance(b, CodeBlock)]
    assert len(blocks) == 1
    assert blocks[0].language is None
    assert blocks[0].symbol is None
    assert blocks[0].text == source.decode()
