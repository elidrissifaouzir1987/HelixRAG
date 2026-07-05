"""Orchestration du chat (R5, FR-002/004/014, SC-008) — cœur d'US1.

`generate_response` est un générateur asynchrone qui produit des événements SSE
`(event, data)` conformes à contracts/sse.md et PERSISTE au fil de l'eau :

1. crée le message assistant (state=streaming implicite via COMPLETE en fin) ;
2. retrieve hybride scopé → passages ;
3. si aucun passage : chemin « aucune source » — réponse FIXE, AUCUN appel LLM de
   génération sourcée (FR-002), citations vides, done ;
4. sinon : assemble le prompt (système fixe + passages en données), streame le
   provider (delta), parse les [n] cités, persiste citations + usage + trace,
   émet suggestions, done ;
5. interruption / erreur provider → message finalisé `interrupted`/`error` avec le
   partiel, jamais de corruption (SC-008).

Le service ne connaît ni FastAPI ni le verrou de conversation (gérés par la route).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.chat.citations import resolve_cited_ranks
from helixrag_core.chat.prompts import (
    NO_SOURCE_ANSWER,
    SYSTEM_ANSWER,
    PromptPassage,
    build_user_message,
    passage_section_label,
)
from helixrag_core.chat.titles import generate_suggestions, generate_title
from helixrag_core.config import Settings
from helixrag_core.llm.catalog import estimate_cost_usd
from helixrag_core.llm.chat import (
    ChatMessage,
    ChatProvider,
    DeltaEvent,
    ErrorEvent,
    UsageEvent,
)
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models import User
from helixrag_core.models.chat import (
    AnswerTrace,
    Citation,
    Conversation,
    Message,
    MessageRole,
    MessageState,
)
from helixrag_core.retrieval.backend import SearchBackend
from helixrag_core.retrieval.service import RetrievedPassage, retrieve

# (event_name, data) — le routeur les convertit en ServerSentEvent.
SseData = dict[str, object]
SseEvent = tuple[str, SseData]


@dataclass
class ChatDeps:
    session: AsyncSession
    backend: SearchBackend
    ml: MLClientProtocol
    settings: Settings
    # Provider de génération (Ollama sans clé par défaut) ; None → pas de génération
    # possible → traité comme « aucune source » sûr si retrieval vide, sinon erreur.
    provider: ChatProvider
    # Provider auxiliaire pour titre/suggestions/réécriture (souvent le même).
    aux_provider: ChatProvider | None = None


def _citation_out(passage: RetrievedPassage, rank: int, was_cited: bool) -> SseData:
    return {
        "rank": rank,
        "chunk_id": str(passage.chunk_id),
        "document_id": str(passage.document_id),
        "document_title": passage.document_title,
        "doc_type": passage.doc_type.value,
        "snippet": passage.snippet,
        "section_path": passage.section_path,
        "page": passage.page,
        "t0": passage.t0,
        "t1": passage.t1,
        "version_no": passage.version_no,
        "was_cited": was_cited,
    }


async def _history(session: AsyncSession, conversation_id: uuid.UUID) -> list[ChatMessage]:
    """Historique des messages complets (hors superseded) pour le contexte."""
    rows = await session.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.superseded_by.is_(None),
            Message.state == MessageState.COMPLETE,
        )
        .order_by(Message.position)
    )
    result: list[ChatMessage] = []
    for m in rows:
        if m.role == MessageRole.USER:
            result.append(ChatMessage(role="user", content=m.content))
        elif m.role == MessageRole.ASSISTANT:
            result.append(ChatMessage(role="assistant", content=m.content))
    return result


def truncate_history(history: list[ChatMessage], max_chars: int) -> list[ChatMessage]:
    """Garde le suffixe le plus récent tenant dans le budget (troncature contrôlée).

    Le dernier message est toujours conservé, même s'il dépasse seul le budget.
    """
    kept: list[ChatMessage] = []
    total = 0
    for message in reversed(history):
        size = len(message.content)
        if kept and total + size > max_chars:
            break
        kept.append(message)
        total += size
    kept.reverse()
    return kept


async def generate_response(
    deps: ChatDeps,
    conversation: Conversation,
    user: User,
    question: str,
    *,
    assistant_message: Message,
    is_first_exchange: bool,
) -> AsyncIterator[SseEvent]:
    """Génère la réponse à `question` et streame les événements SSE.

    `assistant_message` a déjà été créé et flushé par la route (id connu pour
    `message_start`). L'historique inclut le message utilisateur déjà persisté.
    """
    session = deps.session
    scope = [uuid.UUID(c) for c in conversation.scope_collection_ids] or None

    mid = str(assistant_message.id)
    yield ("message_start", {"message_id": mid, "model_id": conversation.model_id})

    # ── Retrieval hybride scopé ──
    result = await retrieve(
        session,
        deps.backend,
        deps.ml,
        deps.settings,
        query=question,
        user=user,
        scope_collection_ids=scope,
    )
    passages = result.passages

    # Trace admin (FR-015) — persistée quel que soit le chemin.
    session.add(
        AnswerTrace(
            message_id=assistant_message.id,
            rewritten_queries=result.trace.rewritten_queries,
            candidates=result.trace.candidates,
            kept=result.trace.kept,
            timings_ms=result.trace.timings_ms,
        )
    )

    # ── Chemin « aucune source » (FR-002) : réponse FIXE, aucun appel LLM ──
    if not passages:
        yield ("citations", {"passages": []})
        yield ("delta", {"text": NO_SOURCE_ANSWER, "message_id": mid})
        assistant_message.content = NO_SOURCE_ANSWER
        assistant_message.state = MessageState.COMPLETE
        assistant_message.usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
        yield ("citations_final", {"cited_ranks": [], "message_id": mid})
        yield (
            "usage",
            {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "message_id": mid},
        )
        await _maybe_title(deps, conversation, question, is_first_exchange)
        yield ("done", {"message_id": mid, "state": "complete"})
        return

    # Émet les citations FOURNIES avant le texte (panneau sources immédiat).
    yield (
        "citations",
        {"passages": [_citation_out(p, i + 1, was_cited=False) for i, p in enumerate(passages)]},
    )

    # ── Synthèse citée (chemin factorisé, réutilisé par la recherche approfondie) ──
    answer, stream_error = None, None
    async for kind, payload in stream_cited_answer(
        deps,
        conversation,
        question,
        passages,
        assistant_message=assistant_message,
        message_id=mid,
    ):
        if kind == "__error__":
            stream_error = str(payload)
        elif kind == "__answer__":
            answer = str(payload)
        else:
            yield (kind, payload)  # type: ignore[misc]

    if stream_error is not None:
        yield (
            "error",
            {"code": "provider_error", "message": stream_error, "message_id": mid},
        )
        yield ("done", {"message_id": mid, "state": "interrupted"})
        return

    # ── Suggestions de suivi (omises si échec) ──
    suggestions = await generate_suggestions(
        deps.aux_provider, conversation.model_id, question, answer or ""
    )
    if suggestions:
        yield ("suggestions", {"items": suggestions})

    await _maybe_title(deps, conversation, question, is_first_exchange)
    yield ("done", {"message_id": mid, "state": "complete"})


async def stream_cited_answer(
    deps: ChatDeps,
    conversation: Conversation,
    question: str,
    passages: list[RetrievedPassage],
    *,
    assistant_message: Message,
    message_id: str,
) -> AsyncIterator[tuple[str, object]]:
    """Streame une réponse SOURCÉE à partir de `passages` déjà retenus (R5, FR-014).

    Cœur commun du chat standard ET de la synthèse de recherche approfondie :
    - assemble le prompt (passages numérotés en données, jamais dans le système) ;
    - streame les `delta` puis résout les citations serveur et persiste `Citation`s ;
    - fixe l'usage + l'état COMPLETE du message.

    Émet des événements SSE réels `(delta|citations_final|usage, data)` PLUS deux
    marqueurs internes non-SSE : `("__answer__", texte)` en cas de succès, ou
    `("__error__", message)` sur coupure provider (l'appelant décide de la
    finalisation error/interrupted, unifiée entre chat direct et deep search).
    L'appelant a déjà émis l'événement `citations` (panneau sources)."""
    session = deps.session
    prompt_passages = [
        PromptPassage(
            rank=i + 1,
            title=p.document_title,
            section=passage_section_label(p.section_path, p.page, p.t0),
            text=p.text,
        )
        for i, p in enumerate(passages)
    ]
    rank_to_passage = {i + 1: p for i, p in enumerate(passages)}

    history = truncate_history(
        await _history(session, conversation.id), deps.settings.chat_history_max_chars
    )
    user_message = build_user_message(question, prompt_passages)
    # Remplace le dernier message utilisateur (texte nu) par la version encadrée.
    if history and history[-1].role == "user":
        history = history[:-1]
    provider_messages = [*history, ChatMessage(role="user", content=user_message)]

    collected: list[str] = []
    input_tokens = 0
    output_tokens = 0
    stream_error: str | None = None
    try:
        async for event in deps.provider.stream_chat(
            system=SYSTEM_ANSWER, messages=provider_messages, model=conversation.model_id
        ):
            if isinstance(event, DeltaEvent):
                collected.append(event.text)
                yield ("delta", {"text": event.text, "message_id": message_id})
            elif isinstance(event, UsageEvent):
                input_tokens = event.usage.input_tokens
                output_tokens = event.usage.output_tokens
            elif isinstance(event, ErrorEvent):
                stream_error = event.message
                break
    except Exception as exc:
        stream_error = f"{type(exc).__name__}: {exc}"[:300]

    answer = "".join(collected)
    assistant_message.content = answer

    if stream_error is not None:
        # Partiel conservé, message marqué interrompu (SC-008) — relançable.
        assistant_message.state = MessageState.INTERRUPTED
        yield ("__error__", stream_error)
        return

    cited_ranks = resolve_cited_ranks(answer, set(rank_to_passage))
    _persist_citations(session, assistant_message, rank_to_passage, cited_ranks)

    cost = estimate_cost_usd(conversation.model_id, input_tokens, output_tokens)
    assistant_message.usage = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": round(cost, 6),
    }
    assistant_message.state = MessageState.COMPLETE

    yield ("citations_final", {"cited_ranks": sorted(cited_ranks), "message_id": message_id})
    yield (
        "usage",
        {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": round(cost, 6),
            "message_id": message_id,
        },
    )
    yield ("__answer__", answer)


async def _maybe_title(
    deps: ChatDeps, conversation: Conversation, question: str, is_first_exchange: bool
) -> None:
    if not is_first_exchange:
        return
    conversation.title = await generate_title(
        deps.aux_provider, conversation.model_id, question
    )


# ── Duel (T024) : deux modèles, un seul retrieval, streams entrelacés ─────────


def _persist_citations(
    session: AsyncSession,
    message: Message,
    rank_to_passage: dict[int, RetrievedPassage],
    cited_ranks: set[int],
) -> None:
    for rank, passage in rank_to_passage.items():
        session.add(
            Citation(
                message_id=message.id,
                chunk_id=passage.chunk_id,
                rank=rank,
                score=passage.score,
                snippet=passage.snippet,
                version_no=passage.version_no,
                was_cited=rank in cited_ranks,
            )
        )


@dataclass
class _DuelBranch:
    message: Message
    model_id: str
    provider: ChatProvider
    collected: list[str]
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None
    done: bool = False


async def generate_duel_response(
    deps: ChatDeps,
    conversation: Conversation,
    user: User,
    question: str,
    *,
    branch_a: tuple[Message, str, ChatProvider],
    branch_b: tuple[Message, str, ChatProvider],
    duel_group: uuid.UUID,
    is_first_exchange: bool,
) -> AsyncIterator[SseEvent]:
    """Duel : UN retrieval partagé, DEUX modèles streamés EN PARALLÈLE (sse.md).

    Émet `message_start` (avec `duel_model_ids`), un unique `citations` partagé,
    des `delta` entrelacés porteurs de `message_id`, puis par branche
    `citations_final` + `usage`, et enfin un SEUL `done`. Pas de suggestions.
    Une erreur d'un provider marque SON message `error` ; l'autre continue.
    """
    session = deps.session
    scope = [uuid.UUID(c) for c in conversation.scope_collection_ids] or None

    branches = [
        _DuelBranch(message=m, model_id=mid, provider=p, collected=[])
        for (m, mid, p) in (branch_a, branch_b)
    ]
    yield (
        "message_start",
        {
            # message_id principal = première branche (compat sse.md single-id) ;
            # duel_model_ids porte les deux ids de message + leur modèle.
            "message_id": str(branches[0].message.id),
            "model_id": conversation.model_id,
            "duel_model_ids": [
                {"message_id": str(b.message.id), "model_id": b.model_id}
                for b in branches
            ],
        },
    )

    # ── Retrieval hybride scopé UNIQUE (mêmes passages pour les deux) ──
    result = await retrieve(
        session, deps.backend, deps.ml, deps.settings,
        query=question, user=user, scope_collection_ids=scope,
    )
    passages = result.passages

    # Trace admin par branche (chaque message a sa propre trace, même retrieval).
    for b in branches:
        session.add(
            AnswerTrace(
                message_id=b.message.id,
                rewritten_queries=result.trace.rewritten_queries,
                candidates=result.trace.candidates,
                kept=result.trace.kept,
                timings_ms=result.trace.timings_ms,
            )
        )

    # ── Chemin « aucune source » : réponse FIXE identique aux deux, aucun LLM ──
    if not passages:
        yield ("citations", {"passages": []})
        for b in branches:
            mid = str(b.message.id)
            yield ("delta", {"text": NO_SOURCE_ANSWER, "message_id": mid})
            b.message.content = NO_SOURCE_ANSWER
            b.message.state = MessageState.COMPLETE
            b.message.usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
            yield ("citations_final", {"cited_ranks": [], "message_id": mid})
            yield (
                "usage",
                {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "message_id": mid},
            )
        await _maybe_title(deps, conversation, question, is_first_exchange)
        yield ("done", {"message_id": str(branches[0].message.id), "state": "complete"})
        return

    # ── Assemblage du prompt partagé (passages numérotés) ──
    prompt_passages = [
        PromptPassage(
            rank=i + 1,
            title=p.document_title,
            section=passage_section_label(p.section_path, p.page, p.t0),
            text=p.text,
        )
        for i, p in enumerate(passages)
    ]
    rank_to_passage = {i + 1: p for i, p in enumerate(passages)}

    yield (
        "citations",
        {"passages": [_citation_out(p, i + 1, was_cited=False) for i, p in enumerate(passages)]},
    )

    history = truncate_history(
        await _history(session, conversation.id), deps.settings.chat_history_max_chars
    )
    user_message = build_user_message(question, prompt_passages)
    if history and history[-1].role == "user":
        history = history[:-1]
    provider_messages = [*history, ChatMessage(role="user", content=user_message)]

    # ── Streaming parallèle : chaque branche pousse ses fragments dans une queue ──
    queue: asyncio.Queue[tuple[str, object]] = asyncio.Queue()

    async def _drive(branch: _DuelBranch) -> None:
        mid = str(branch.message.id)
        try:
            async for event in branch.provider.stream_chat(
                system=SYSTEM_ANSWER, messages=provider_messages, model=branch.model_id
            ):
                if isinstance(event, DeltaEvent):
                    branch.collected.append(event.text)
                    await queue.put(("delta", {"text": event.text, "message_id": mid}))
                elif isinstance(event, UsageEvent):
                    branch.input_tokens = event.usage.input_tokens
                    branch.output_tokens = event.usage.output_tokens
                elif isinstance(event, ErrorEvent):
                    branch.error = event.message
                    break
        except Exception as exc:  # coupure provider — l'autre branche continue
            branch.error = f"{type(exc).__name__}: {exc}"[:300]
        finally:
            await queue.put(("__end__", branch))

    tasks = [asyncio.create_task(_drive(b)) for b in branches]
    remaining = len(branches)

    try:
        while remaining > 0:
            kind, payload = await queue.get()
            if kind == "delta":
                assert isinstance(payload, dict)
                yield ("delta", payload)
            elif kind == "__end__":
                assert isinstance(payload, _DuelBranch)
                async for ev in _finalize_branch(
                    deps, conversation, payload, rank_to_passage
                ):
                    yield ev
                remaining -= 1
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # Titre auto (une seule fois, sur le modèle courant de la conversation).
    await _maybe_title(deps, conversation, question, is_first_exchange)
    yield ("done", {"message_id": str(branches[0].message.id), "state": "complete"})


async def _finalize_branch(
    deps: ChatDeps,
    conversation: Conversation,
    branch: _DuelBranch,
    rank_to_passage: dict[int, RetrievedPassage],
) -> AsyncIterator[SseEvent]:
    """Finalise une branche de duel : citations/usage OU error (message_id porté)."""
    session = deps.session
    mid = str(branch.message.id)
    answer = "".join(branch.collected)
    branch.message.content = answer

    if branch.error is not None:
        branch.message.state = MessageState.ERROR
        yield (
            "error",
            {"code": "provider_error", "message": branch.error, "message_id": mid},
        )
        return

    cited_ranks = resolve_cited_ranks(answer, set(rank_to_passage))
    _persist_citations(session, branch.message, rank_to_passage, cited_ranks)

    cost = estimate_cost_usd(branch.model_id, branch.input_tokens, branch.output_tokens)
    branch.message.usage = {
        "input_tokens": branch.input_tokens,
        "output_tokens": branch.output_tokens,
        "cost_usd": round(cost, 6),
    }
    branch.message.state = MessageState.COMPLETE

    yield ("citations_final", {"cited_ranks": sorted(cited_ranks), "message_id": mid})
    yield (
        "usage",
        {
            "input_tokens": branch.input_tokens,
            "output_tokens": branch.output_tokens,
            "cost_usd": round(cost, 6),
            "message_id": mid,
        },
    )
