"""Jeu de démo « Démo Omniscia » (006, T005) — point d'entrée CLI réutilisable.

La logique de génération vit dans `helixrag_core.demo` (toujours importable par
l'API pour POST /demo/seed). Ce module la ré-exporte pour un usage direct :

    uv run python seed/generate_demo.py [dossier_cible]

produit sur disque le corpus multi-formats (≥ 12 fichiers / ≥ 5 familles). Il est
aussi importable comme module (`from seed.generate_demo import generate_demo_files`).
"""

from __future__ import annotations

from pathlib import Path

from helixrag_core.demo import (
    COLLECTION_NAME,
    DemoFile,
    generate_demo_files,
    generate_office_files,
    write_demo_files,
)

__all__ = [
    "COLLECTION_NAME",
    "DemoFile",
    "generate_demo_files",
    "generate_office_files",
    "write_demo_files",
]


def main() -> None:
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent / "corpus")
    paths = write_demo_files(target)
    print(f"{len(paths)} fichiers de démo écrits dans {target}")


if __name__ == "__main__":
    main()
