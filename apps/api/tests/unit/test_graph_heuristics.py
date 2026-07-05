"""Extraction heuristique locale sans LLM (T003, FR-010).

Noms propres récurrents (≥2), bigrammes capitalisés, filtrage stopwords FR/EN,
type OTHER. Le début de phrase seul ne fabrique pas d'entité.
"""

from __future__ import annotations

from helixrag_core.graph.heuristics import extract_entities
from helixrag_core.models.entity import EntityKind


def _names(text: str, **kw: int) -> set[str]:
    return {c.name for c in extract_entities(text, **kw)}


def test_recurring_proper_noun_extracted() -> None:
    text = (
        "Omniscia est un projet. Omniscia avance bien. "
        "Le projet Omniscia est prometteur."
    )
    cands = extract_entities(text)
    names = {c.normalized: c for c in cands}
    assert "omniscia" in names
    assert names["omniscia"].count >= 2
    assert all(c.kind == EntityKind.OTHER for c in cands)


def test_capitalized_bigram_extracted() -> None:
    text = "Le rapport de Jean Dupont est clair. Jean Dupont a signé."
    names = _names(text)
    assert "Jean Dupont" in names


def test_stopwords_filtered_even_when_capitalized() -> None:
    # « Le », « Les », « The », « This » en début de phrase ne sont pas des entités.
    text = "Le chat dort. Les oiseaux chantent. The end. This is it."
    cands = extract_entities(text)
    normalized = {c.normalized for c in cands}
    assert "le" not in normalized
    assert "les" not in normalized
    assert "the" not in normalized
    assert "this" not in normalized


def test_sentence_initial_only_word_not_entity() -> None:
    # « Bonjour » n'apparaît qu'en début de phrase et une seule fois → pas retenu.
    text = "Bonjour tout le monde. Comment allez vous aujourd hui."
    normalized = {c.normalized for c in extract_entities(text)}
    assert "bonjour" not in normalized
    assert "comment" not in normalized


def test_word_appearing_mid_sentence_is_proper() -> None:
    # « Paris » apparaît en milieu de phrase → nom propre plausible, retenu même
    # avec une seule occurrence.
    text = "La ville de Paris est belle."
    normalized = {c.normalized for c in extract_entities(text)}
    assert "paris" in normalized


def test_empty_text_returns_empty() -> None:
    assert extract_entities("") == []
    assert extract_entities("   ") == []


def test_results_sorted_by_count_desc() -> None:
    text = (
        "Alpha Alpha Alpha travaille. Beta Beta collabore. Gamma existe ici aussi."
    )
    cands = extract_entities(text)
    counts = [c.count for c in cands]
    assert counts == sorted(counts, reverse=True)
