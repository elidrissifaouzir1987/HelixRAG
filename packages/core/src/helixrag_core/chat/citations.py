"""Résolution des citations côté serveur (R5, FR-014).

Le modèle produit du texte contenant des `[n]`. Le serveur :
1. fournit les passages numérotés [1..n] (construits par chat/prompts) ;
2. parse le texte FINAL pour extraire les `[n]` réellement présents ;
3. ne marque `was_cited=True` que les rangs FOURNIS et cités — un `[n]` inconnu
   (rang absent des passages) reste du TEXTE BRUT, jamais résolu en source.

Aucune référence n'est donc fabriquée par le modèle : zéro citation cassée par
construction (SC-001).
"""

from __future__ import annotations

import re

# Un ou plusieurs entiers entre crochets : [1], [2][3], [1, 2].
_CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def parse_cited_ranks(text: str) -> set[int]:
    """Ensemble des rangs `[n]` présents dans le texte (n ≥ 1)."""
    ranks: set[int] = set()
    for match in _CITATION_RE.finditer(text):
        for part in match.group(1).split(","):
            part = part.strip()
            if part.isdigit():
                value = int(part)
                if value >= 1:
                    ranks.add(value)
    return ranks


def resolve_cited_ranks(text: str, available_ranks: set[int]) -> set[int]:
    """Rangs cités ∩ rangs FOURNIS. Un `[n]` hors périmètre n'est jamais résolu."""
    return parse_cited_ranks(text) & available_ranks
