"""Générateur du jeu de démo « Démo Omniscia » (006, T005, FR-004).

Cœur réutilisable et TOUJOURS importable (paquet `helixrag_core`) ; le module
`seed/generate_demo.py` en est le point d'entrée CLI qui ré-exporte tout ceci.

Produit EN MÉMOIRE (ou sur disque) un corpus synthétique multi-formats (≥ 12 fichiers,
≥ 5 familles) 100 % local, sans aucune clé API. Les contenus sont COHÉRENTS avec
`eval/dataset.jsonl` : chaque document « in_corpus » attendu par l'éval y figure, avec
les mots-clés attendus, pour que l'éval RAG tourne sur le corpus démo (SC-004).

Familles couvertes :
- **texte** (md/txt) : documents structurés portant l'essentiel du corpus d'éval
  (Guide Ollama, Catalogue produits, Architecture, Citations, Fusion, Providers,
  Permissions) — extraits en PUR PYTHON (aucun service ML requis) ;
- **code** (py/ts) : deux extraits illustrant l'ingestion et le client SSE ;
- **bureautique** (pdf/docx/pptx/xlsx) : générés via reportlab / python-docx /
  python-pptx / openpyxl (dépendances du groupe dev racine — générateur seulement) ;
- **image** (png) : une image portant du texte (Pillow) → OCR à l'ingestion ;
- **audio** (wav) : un signal sinusoïdal (stdlib `wave`) — la transcription réelle est
  faite par ml-inference ; ici c'est un porteur de la famille audio.

Le chargement côté serveur (POST /demo/seed) injecte ces octets via le MÊME chemin
que l'upload (blob + IngestJob + file), avec dédup par hash → re-seed idempotent.
"""

from __future__ import annotations

import io
import math
import struct
import wave
from dataclasses import dataclass

COLLECTION_NAME = "Démo Omniscia"


@dataclass(frozen=True)
class DemoFile:
    """Un fichier de démo : nom (extension → famille) + octets générés."""

    filename: str
    data: bytes


# ── Contenus texte (couvrent eval/dataset.jsonl — mots-clés attendus inclus) ──

_GUIDE_OLLAMA_MD = """\
# Guide Ollama

Ce guide explique comment installer Ollama en local pour servir des modèles
sans aucune clé API.

## Installation

Pour installer Ollama, téléchargez le binaire officiel depuis le site du projet,
puis lancez le service local. Une fois le binaire installé, les modèles locaux
sont disponibles hors-ligne.

## Modèles locaux

Les modèles servis par Ollama coûtent zéro : ils ne sont jamais bloqués par un
quota de coût.
"""

_CATALOGUE_MD = """\
# Catalogue produits

Ce catalogue décrit la disponibilité des références produit.

| Référence | Libellé | Disponibilité |
| --- | --- | --- |
| OMN-1004 | Boîtier compact | en stock |
| OMN-1005 | Station d'accueil | en stock |
| OMN-1006 | Adaptateur secteur | rupture |

Le produit OMN-1005 est actuellement en stock et disponible à la vente.
"""

_ARCHITECTURE_MD = """\
# Architecture

La plateforme est une base de connaissances RAG multimodale, locale d'abord.

## Modèles

La plateforme utilise le modèle d'embeddings BGE-M3 multilingue pour vectoriser
les passages. Le reranker BGE-reranker (cross-encoder) reclasse ensuite les
passages retenus.

## Stockage

Postgres avec l'extension pgvector est la source de vérité unique des données
(documents, passages, vecteurs).

## Transport

Le flux de réponse est transmis au client en SSE (streaming), mot à mot.
"""

_CITATIONS_MD = """\
# Citations

Les citations sont construites côté serveur à partir des passages numérotés
fournis au modèle. Le modèle ne fabrique jamais de référence : le serveur résout
les numéros réellement présents dans le texte.

## Aucune source

Quand aucune source ne couvre la question, la réponse le dit de façon explicite :
la plateforme n'invente rien et n'affiche aucune source.

## Flux interrompu

Un flux interrompu laisse un message à l'état interrompue, avec le contenu
partiel conservé et relançable.
"""

_FUSION_MD = """\
# Fusion

La fusion RRF des résultats de recherche combine les listes candidates par rang :
chaque passage cumule un score inverse de son rang dans chaque liste.

## Seuil de confiance

Le seuil de confiance du retrieval vaut 0.3 par défaut après le rerank ; sous ce
seuil, la réponse emprunte le chemin « aucune source ».

## Expansion de graphe

L'expansion de graphe tire les chunks voisins via les entités partagées, à un
saut de distance, pour enrichir les candidats.
"""

_PROVIDERS_MD = """\
# Providers

Les fournisseurs LLM supportés sont anthropic, openai, google (gemini) et ollama
en local. Les modèles locaux ne nécessitent aucune clé.

## Stockage des clés

Les clés API sont chiffrées au repos avec Fernet et sont write-only : une clé
enregistrée n'est jamais relue ni renvoyée par l'API.
"""

_PERMISSIONS_MD = """\
# Permissions

Le périmètre (scope) des collections est appliqué directement dans la requête de
recherche : seuls les passages des collections autorisées de l'utilisateur sont
considérés. Le scope se compose de collections ; une requête hors périmètre ne
retourne aucune source.
"""

_NOTES_TXT = (
    "Note interne — jeu de démonstration.\n\n"
    "Ce corpus synthétique illustre l'ingestion multi-formats de la plateforme : "
    "texte, bureautique, image, audio et code.\n\n"
    "Toutes les données sont fictives ; aucune clé API n'est requise pour les "
    "ingérer.\n"
)

_INGEST_PY = '''\
"""Extrait de démonstration : squelette d'ingestion local."""


def ingest(path: str) -> int:
    """Retourne le nombre de passages produits pour un document local."""
    passages = extract_passages(path)
    return len(passages)


def extract_passages(path: str) -> list[str]:
    """Découpe naïve d'un fichier texte en passages (démonstration)."""
    with open(path, encoding="utf-8") as handle:
        blocks = handle.read().split("\\n\\n")
    return [block.strip() for block in blocks if block.strip()]
'''

_SSE_CLIENT_TS = """\
// Extrait de démonstration : lecture d'un flux SSE côté client.
export async function readStream(url: string): Promise<string> {
  const response = await fetch(url);
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let text = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    text += decoder.decode(value, { stream: true });
  }
  return text;
}
"""


def _text_files() -> list[DemoFile]:
    entries = {
        "guide-ollama.md": _GUIDE_OLLAMA_MD,
        "catalogue-produits.md": _CATALOGUE_MD,
        "architecture.md": _ARCHITECTURE_MD,
        "citations.md": _CITATIONS_MD,
        "fusion.md": _FUSION_MD,
        "providers.md": _PROVIDERS_MD,
        "permissions.md": _PERMISSIONS_MD,
        "notes-demo.txt": _NOTES_TXT,
    }
    return [
        DemoFile(name, text.encode("utf-8")) for name, text in entries.items()
    ]


def _code_files() -> list[DemoFile]:
    return [
        DemoFile("ingest.py", _INGEST_PY.encode("utf-8")),
        DemoFile("sse-client.ts", _SSE_CLIENT_TS.encode("utf-8")),
    ]


# ── Bureautique (dépendances du groupe dev racine — générateur seulement) ──


def _pdf_file() -> DemoFile:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    text = pdf.beginText(72, 800)
    text.textLine("Rapport de démonstration Omniscia")
    text.textLine("")
    text.textLine("La plateforme ingère PDF, bureautique, image, audio et code.")
    text.textLine("Les citations sont construites côté serveur, jamais par le modèle.")
    pdf.drawText(text)
    pdf.showPage()
    pdf.save()
    return DemoFile("rapport-demo.pdf", buffer.getvalue())


def _docx_file() -> DemoFile:
    from docx import Document as DocxDocument

    document = DocxDocument()
    document.add_heading("Note de service — Démo", level=1)
    document.add_paragraph(
        "Cette note de démonstration illustre l'extraction bureautique locale."
    )
    document.add_paragraph(
        "Le pipeline transforme chaque document en passages consultables et ancrés."
    )
    buffer = io.BytesIO()
    document.save(buffer)
    return DemoFile("note-service.docx", buffer.getvalue())


def _pptx_file() -> DemoFile:
    from pptx import Presentation
    from pptx.util import Inches

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = "Présentation Démo Omniscia"
    box = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(8), Inches(2))
    box.text_frame.text = (
        "Base de connaissances vivante et locale : ingestion multimodale, "
        "recherche citée, quotas d'usage."
    )
    buffer = io.BytesIO()
    presentation.save(buffer)
    return DemoFile("presentation-demo.pptx", buffer.getvalue())


def _xlsx_file() -> DemoFile:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Budget"
    sheet.append(["Catégorie", "Prévu", "Réalisé"])
    sheet.append(["Infrastructure", 10000, 9400])
    sheet.append(["Modèles locaux", 0, 0])
    sheet.append(["Total", 10000, 9400])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return DemoFile("budget-demo.xlsx", buffer.getvalue())


# ── Image (Pillow) : porteur de texte → OCR à l'ingestion ──


def _png_file() -> DemoFile:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (640, 200), color=(245, 245, 250))
    draw = ImageDraw.Draw(image)
    draw.text((20, 90), "OMNISCIA DEMO — schema d'architecture", fill=(20, 20, 40))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return DemoFile("schema-demo.png", buffer.getvalue())


# ── Audio (stdlib wave) : sinus 440 Hz (la transcription réelle vient de ml) ──


def _wav_file() -> DemoFile:
    framerate = 16000
    duration_s = 1.0
    amplitude = 12000
    frequency = 440.0
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(framerate)
        frames = bytearray()
        for i in range(int(framerate * duration_s)):
            sample = int(amplitude * math.sin(2 * math.pi * frequency * i / framerate))
            frames += struct.pack("<h", sample)
        wav.writeframes(bytes(frames))
    return DemoFile("extrait-audio.wav", buffer.getvalue())


def generate_office_files() -> list[DemoFile]:
    """Fichiers bureautiques + image + audio (dépendent des libs du groupe dev).

    Chaque générateur importe sa lib paresseusement : on saute individuellement
    ceux dont la dépendance manque (image installée avec --no-dev) au lieu de
    tout perdre sur le premier ImportError. _wav_file est stdlib, jamais sauté.
    """
    files: list[DemoFile] = []
    for factory in (
        _pdf_file,
        _docx_file,
        _pptx_file,
        _xlsx_file,
        _png_file,
        _wav_file,
    ):
        try:
            files.append(factory())
        except ImportError:
            continue
    return files


def generate_demo_files(*, include_binaries: bool = True) -> list[DemoFile]:
    """Corpus de démo complet (≥ 12 fichiers / ≥ 5 familles).

    `include_binaries=False` : renvoie seulement les familles PUR PYTHON (texte +
    code) — utile là où le service ML (bureautique/image/audio) n'est pas disponible.

    Les générateurs binaires (reportlab/docx/pptx/openpyxl/Pillow) sont des
    dépendances du groupe dev : dans une image produite avec `--no-dev`, on
    dégrade silencieusement en texte+code (qui portent tout le contenu de
    l'éval) plutôt que de faire échouer POST /demo/seed en ImportError.
    """
    files = _text_files() + _code_files()
    if include_binaries:
        files += generate_office_files()
    return files


def write_demo_files(target_dir: str) -> list[str]:
    """Écrit le corpus sur disque (outil de développement) ; retourne les chemins."""
    from pathlib import Path

    directory = Path(target_dir)
    directory.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for demo in generate_demo_files():
        path = directory / demo.filename
        path.write_bytes(demo.data)
        written.append(str(path))
    return written


__all__ = [
    "COLLECTION_NAME",
    "DemoFile",
    "generate_demo_files",
    "generate_office_files",
    "write_demo_files",
]
