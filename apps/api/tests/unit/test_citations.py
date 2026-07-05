"""TDD parsing des citations serveur (R5) : [n] connus/inconnus, was_cited."""

from __future__ import annotations

from helixrag_core.chat.citations import parse_cited_ranks, resolve_cited_ranks
from helixrag_core.chat.prompts import PromptPassage, build_user_message


def test_parse_simple_and_grouped_ranks() -> None:
    text = "La réponse est A [1]. Voir aussi [2][3] et une liste [4, 5]."
    assert parse_cited_ranks(text) == {1, 2, 3, 4, 5}


def test_unknown_rank_not_resolved() -> None:
    # Le modèle cite [9] mais seuls 1..2 ont été fournis : [9] reste texte brut.
    text = "D'après [1] et [9], la valeur augmente."
    resolved = resolve_cited_ranks(text, available_ranks={1, 2})
    assert resolved == {1}
    assert 9 not in resolved


def test_no_citation_no_resolution() -> None:
    assert resolve_cited_ranks("réponse sans référence", {1, 2, 3}) == set()


def test_build_user_message_wraps_passages_as_data() -> None:
    passages = [
        PromptPassage(rank=1, title="Doc A", section="page 3", text="contenu A"),
        PromptPassage(rank=2, title="Doc B", section="", text="contenu B"),
    ]
    message = build_user_message("Ma question ?", passages)
    # Les passages sont ENCADRÉS en blocs de données, numérotés.
    assert "<document_data>" in message
    assert "[1] Doc A — page 3" in message
    assert "[2] Doc B" in message
    assert "Ma question ?" in message


def test_build_user_message_without_passages_is_raw_question() -> None:
    assert build_user_message("Question seule", []) == "Question seule"
