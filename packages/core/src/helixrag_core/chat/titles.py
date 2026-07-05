"""Titre auto + suggestions de suivi + réécriture (R5).

Utilise le provider de la conversation quand il est disponible ; repli heuristique
local sinon (jamais bloquant, constitution I). Les suggestions sont omises si l'appel
échoue (contrat SSE : événement `suggestions` absent).
"""

from __future__ import annotations

from helixrag_core.chat.prompts import (
    SYSTEM_REWRITE,
    SYSTEM_SUGGESTIONS,
    SYSTEM_TITLE,
)
from helixrag_core.llm.chat import ChatMessage, ChatProvider, ProviderError

_TITLE_MAX = 60


def heuristic_title(question: str) -> str:
    """Titre de repli : premiers mots de la question, capitalisés."""
    words = question.strip().split()
    title = " ".join(words[:8])[:_TITLE_MAX].strip()
    if not title:
        return "Nouvelle conversation"
    return title[0].upper() + title[1:]


async def generate_title(
    provider: ChatProvider | None, model: str, question: str
) -> str:
    if provider is None:
        return heuristic_title(question)
    try:
        raw = await provider.complete(
            system=SYSTEM_TITLE,
            messages=[ChatMessage(role="user", content=question)],
            model=model,
        )
    except ProviderError:
        return heuristic_title(question)
    title = raw.strip().strip('"').strip()[:_TITLE_MAX]
    return title or heuristic_title(question)


async def generate_suggestions(
    provider: ChatProvider | None, model: str, question: str, answer: str
) -> list[str]:
    """2-3 questions de suivi. Échec / provider absent → [] (événement omis)."""
    if provider is None:
        return []
    try:
        raw = await provider.complete(
            system=SYSTEM_SUGGESTIONS,
            messages=[
                ChatMessage(role="user", content=question),
                ChatMessage(role="assistant", content=answer),
            ],
            model=model,
        )
    except ProviderError:
        return []
    lines = [line.strip(" -•\t").strip() for line in raw.splitlines()]
    return [line for line in lines if line][:3]


async def rewrite_query(
    provider: ChatProvider | None, model: str, question: str
) -> str:
    """Réécriture optionnelle (R5) : provider dispo → reformulation ; sinon brute."""
    if provider is None:
        return question
    try:
        raw = await provider.complete(
            system=SYSTEM_REWRITE,
            messages=[ChatMessage(role="user", content=question)],
            model=model,
        )
    except ProviderError:
        return question
    rewritten = raw.strip()
    return rewritten or question
