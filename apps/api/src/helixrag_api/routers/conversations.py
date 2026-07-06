"""Conversations : CRUD + messages + POST message SSE + regenerate (US1).

Le flux SSE (contrat sse.md) tourne dans une SESSION dédiée (hors dépendance requête)
committée à la fin du stream, pour persister message/citations/trace même si le client
se déconnecte. Un verrou asyncio par conversation garantit le 409
`generation_in_progress` (une seule génération active à la fois).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette import EventSourceResponse, ServerSentEvent

from helixrag_api.deps import CurrentUserDep, SessionDep, SettingsDep
from helixrag_api.schemas import (
    CitationOut,
    ConversationCreateIn,
    ConversationOut,
    ConversationPatchIn,
    DuelChooseIn,
    MessageOut,
    PostMessageIn,
)
from helixrag_core.chat.deep_search import run_deep_search
from helixrag_core.chat.service import (
    ChatDeps,
    generate_duel_response,
    generate_response,
)
from helixrag_core.config import Settings
from helixrag_core.db import utcnow
from helixrag_core.errors import AppError
from helixrag_core.llm.resolve import resolve_chat_provider
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models import User
from helixrag_core.models.chat import (
    Citation,
    CitationOrigin,
    Conversation,
    Message,
    MessageRole,
    MessageState,
)
from helixrag_core.retrieval import select_search_backend
from helixrag_core.services import conversation_service as convo
from helixrag_core.services import quota_service
from helixrag_core.websearch.provider import WebSearchProvider

router = APIRouter(prefix="/conversations", tags=["conversations"])


class GenerationInProgressError(AppError):
    code = "generation_in_progress"
    status = 409
    default_message = "Une réponse est déjà en cours de génération pour cette conversation"


class DeepSearchDuelConflictError(AppError):
    code = "deep_search_duel_conflict"
    status = 409
    default_message = "La recherche approfondie et le duel de modèles sont incompatibles"


class WebUnavailableError(AppError):
    code = "web_unavailable"
    status = 409
    default_message = (
        "La recherche web n'est pas disponible : aucun fournisseur configuré, ou le "
        "web n'est pas activé pour cette conversation"
    )


def _locks(request: Request) -> dict[uuid.UUID, asyncio.Lock]:
    state = request.app.state
    if not hasattr(state, "conversation_locks"):
        state.conversation_locks = {}
    locks: dict[uuid.UUID, asyncio.Lock] = state.conversation_locks
    return locks


def _view_out(view: convo.ConversationView) -> ConversationOut:
    c = view.conversation
    return ConversationOut(
        id=c.id,
        title=c.title,
        model_id=c.model_id,
        scope_collection_ids=[uuid.UUID(x) for x in c.scope_collection_ids],
        updated_at=c.updated_at,
        message_count=view.message_count,
        scope_stale=view.scope_stale,
        web_enabled=c.web_enabled,
    )


def _conversation_out(
    c: Conversation, message_count: int, *, scope_stale: bool = False
) -> ConversationOut:
    return ConversationOut(
        id=c.id,
        title=c.title,
        model_id=c.model_id,
        scope_collection_ids=[uuid.UUID(x) for x in c.scope_collection_ids],
        updated_at=c.updated_at,
        message_count=message_count,
        scope_stale=scope_stale,
        web_enabled=c.web_enabled,
    )


def _citation_out(c: Citation, docs: dict[uuid.UUID, dict[str, object]]) -> CitationOut:
    """Sérialise une citation. Origin=web → métadonnées URL/site (pas de chunk)."""
    if c.origin == CitationOrigin.WEB:
        return CitationOut(
            rank=c.rank,
            origin="web",
            chunk_id=None,
            document_id=None,
            document_title=c.web_title or c.url or "",
            doc_type="web",
            snippet=c.snippet,
            section_path=[],
            version_no=c.version_no,
            was_cited=c.was_cited,
            url=c.url,
            web_title=c.web_title,
            site=c.site,
        )
    doc = docs.get(c.chunk_id) if c.chunk_id is not None else None
    if doc is None:
        # Interne mais chunk introuvable (document purgé) : citation dégradée mais
        # jamais cassée — on garde rang/extrait/version.
        return CitationOut(
            rank=c.rank,
            origin="internal",
            chunk_id=c.chunk_id,
            document_title="",
            doc_type="text",
            snippet=c.snippet,
            version_no=c.version_no,
            was_cited=c.was_cited,
        )
    return CitationOut(
        rank=c.rank,
        origin="internal",
        chunk_id=c.chunk_id,
        document_id=doc["id"],
        document_title=doc["title"],
        doc_type=doc["doc_type"],
        snippet=c.snippet,
        section_path=doc["section_path"],
        page=doc["page"],
        t0=doc["t0"],
        t1=doc["t1"],
        version_no=c.version_no,
        was_cited=c.was_cited,
    )


@router.get("")
async def list_conversations(
    session: SessionDep, user: CurrentUserDep
) -> list[ConversationOut]:
    views = await convo.list_conversations(session, user)
    return [_view_out(v) for v in views]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    body: ConversationCreateIn, session: SessionDep, user: CurrentUserDep
) -> ConversationOut:
    conversation = await convo.create_conversation(
        session, user, model_id=body.model_id, scope_collection_ids=body.scope_collection_ids
    )
    return _conversation_out(conversation, 0)


@router.patch("/{conversation_id}")
async def patch_conversation(
    conversation_id: uuid.UUID,
    body: ConversationPatchIn,
    session: SessionDep,
    user: CurrentUserDep,
) -> ConversationOut:
    conversation = await convo.get_owned_conversation(session, user, conversation_id)
    await convo.patch_conversation(
        session,
        conversation,
        title=body.title,
        model_id=body.model_id,
        scope_collection_ids=body.scope_collection_ids,
        web_enabled=body.web_enabled,
    )
    messages = await convo.list_messages(session, conversation_id)
    stale = await convo.scope_is_stale(session, conversation)
    return _conversation_out(conversation, len(messages), scope_stale=stale)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, session: SessionDep, user: CurrentUserDep
) -> Response:
    conversation = await convo.get_owned_conversation(session, user, conversation_id)
    await convo.delete_conversation(session, conversation)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/messages")
async def get_messages(
    conversation_id: uuid.UUID,
    response: Response,
    session: SessionDep,
    user: CurrentUserDep,
) -> list[MessageOut]:
    conversation = await convo.get_owned_conversation(session, user, conversation_id)
    # Le scope obsolète (T020) est signalé via l'en-tête (la réponse reste une liste
    # de messages) — l'UI lit X-Scope-Stale pour afficher un bandeau.
    if await convo.scope_is_stale(session, conversation):
        response.headers["X-Scope-Stale"] = "true"
    rows = await convo.list_messages(session, conversation_id)
    docs = await _citation_documents(session, [c for _, cs in rows for c in cs])
    out: list[MessageOut] = []
    for message, citations in rows:
        out.append(
            MessageOut(
                id=message.id,
                position=message.position,
                role=message.role.value,
                content=message.content,
                model_id=message.model_id,
                usage=message.usage,
                state=message.state.value,
                duel_group=message.duel_group,
                citations=[_citation_out(c, docs) for c in citations],
            )
        )
    return out


async def _citation_documents(
    session: SessionDep, citations: list[Citation]
) -> dict[uuid.UUID, dict[str, object]]:
    """Métadonnées document + ancrage pour chaque chunk cité (viewer/panneau)."""
    from sqlalchemy import select

    from helixrag_core.models.document import Chunk, Document, DocumentVersion

    chunk_ids = [c.chunk_id for c in citations if c.chunk_id is not None]
    if not chunk_ids:
        return {}
    rows = await session.execute(
        select(
            Chunk.id, Chunk.section_path, Chunk.page, Chunk.t0, Chunk.t1,
            Document.id, Document.title, Document.doc_type,
        )
        .join(DocumentVersion, DocumentVersion.id == Chunk.version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(Chunk.id.in_(chunk_ids))
    )
    result: dict[uuid.UUID, dict[str, object]] = {}
    for cid, section_path, page, t0, t1, doc_id, title, doc_type in rows.all():
        result[cid] = {
            "id": doc_id, "title": title, "doc_type": doc_type.value,
            "section_path": section_path, "page": page, "t0": t0, "t1": t1,
        }
    return result


# ── SSE : POST message + regenerate ──────────────────────────────────────────


async def _resolve_provider(
    request: Request, settings: Settings, session: object, model_id: str
) -> object:
    """Provider déterministe (tests) ou résolu depuis le modèle (Ollama/cloud).

    L'override de test peut être un provider unique OU un dict {model_id: provider}
    (permet un duel avec deux FakeChatProvider distincts)."""
    override = getattr(request.app.state, "chat_provider_override", None)
    if override is not None:
        if isinstance(override, dict):
            return override.get(model_id, next(iter(override.values())))
        return override
    return await resolve_chat_provider(session, settings, model_id)  # type: ignore[arg-type]


async def _resolve_web_provider(
    request: Request, session: AsyncSession, settings: Settings, *, needed: bool
) -> WebSearchProvider | None:
    """Fournisseur web (005) : override de test via app.state, sinon app_settings.

    `needed=False` → None (aucune construction inutile). Les tests injectent un
    `FakeWebSearchProvider` via `app.state.web_provider_override`."""
    if not needed:
        return None
    override = getattr(request.app.state, "web_provider_override", None)
    if override is not None:
        provider: WebSearchProvider = override
        return provider
    from helixrag_core.websearch.provider import build_web_provider

    return await build_web_provider(session, settings)


async def _stream_events(
    request: Request,
    settings: Settings,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    question: str,
    *,
    regenerate: bool,
    duel_model_id: str | None = None,
    deep_search: bool = False,
    force_web: bool = False,
) -> AsyncIterator[ServerSentEvent]:
    """Générateur SSE : session dédiée committée à la fin (persistance robuste)."""
    session_factory = request.app.state.session_factory
    ml: MLClientProtocol = request.app.state.ml_client
    async with session_factory() as session:
        user = await session.get(User, user_id)
        conversation = await session.get(Conversation, conversation_id)
        if user is None or conversation is None:  # pragma: no cover - vérifié en amont
            return
        # Les tests injectent un provider déterministe via app.state (sans réseau).
        provider = await _resolve_provider(
            request, settings, session, conversation.model_id
        )
        # Fournisseur web (005) : construit uniquement si le web peut jouer pour ce
        # message (activé sur la conversation OU forcé) — évite tout travail sinon.
        web_provider = await _resolve_web_provider(
            request, session, settings,
            needed=conversation.web_enabled or force_web,
        )

        # Inclut les supersédés : les positions doivent rester uniques et croissantes
        # même après un choix de duel / une régénération (contrainte unique position).
        existing = await convo.list_messages(
            session, conversation_id, include_superseded=True
        )
        is_first = len(existing) == 0

        if regenerate:
            last = await convo.last_answer_message(session, conversation_id)
            # Question = dernier message utilisateur.
            user_msgs = [m for m, _ in existing if m.role == MessageRole.USER]
            if not user_msgs:
                return
            question = user_msgs[-1].content
            next_pos = (existing[-1][0].position if existing else 0) + 1
        else:
            next_pos = (existing[-1][0].position if existing else 0) + 1
            session.add(
                Message(
                    conversation_id=conversation_id,
                    position=next_pos,
                    role=MessageRole.USER,
                    content=question,
                    state=MessageState.COMPLETE,
                )
            )
            await session.flush()
            next_pos += 1

        deps = ChatDeps(
            session=session,
            backend=select_search_backend(session, settings.database_url),
            ml=ml,
            settings=settings,
            provider=provider,  # type: ignore[arg-type]
            aux_provider=provider,  # type: ignore[arg-type]
            web_provider=web_provider,
        )

        if duel_model_id is not None and not regenerate:
            async for ev in _run_duel(
                request, settings, deps, conversation, user, question,
                next_pos=next_pos, duel_model_id=duel_model_id, is_first=is_first,
                force_web=force_web,
            ):
                yield ev
            return

        assistant = Message(
            conversation_id=conversation_id,
            position=next_pos,
            role=MessageRole.ASSISTANT,
            content="",
            model_id=conversation.model_id,
            state=MessageState.INTERRUPTED,  # devient complete/error à la fin
        )
        session.add(assistant)
        await session.flush()

        if regenerate and last is not None:
            last.superseded_by = assistant.id

        # Mode approfondi : boucle d'outils pilotée (R3) puis synthèse citée.
        # La régénération rejoue TOUJOURS le mode standard (le mode d'origine n'est pas
        # trivialement rejouable — pas d'état de plan conservé côté message ; documenté).
        stream = (
            run_deep_search(
                deps, conversation, user, question,
                assistant_message=assistant, is_first_exchange=is_first,
            )
            if deep_search and not regenerate
            else generate_response(
                deps, conversation, user, question,
                assistant_message=assistant, is_first_exchange=is_first,
                force_web=force_web,
            )
        )

        try:
            async for event_name, data in stream:
                yield ServerSentEvent(event=event_name, data=_json(data))
            conversation.updated_at = utcnow()
            await session.commit()
        except asyncio.CancelledError:
            # Interruption client : finalise le partiel proprement (SC-008).
            assistant.state = MessageState.INTERRUPTED
            await session.commit()
            raise
        except Exception as exc:
            assistant.state = MessageState.ERROR
            await session.commit()
            yield ServerSentEvent(
                event="error",
                data=_json({"code": "provider_error", "message": str(exc)[:300]}),
            )


async def _run_duel(
    request: Request,
    settings: Settings,
    deps: ChatDeps,
    conversation: Conversation,
    user: User,
    question: str,
    *,
    next_pos: int,
    duel_model_id: str,
    is_first: bool,
    force_web: bool = False,
) -> AsyncIterator[ServerSentEvent]:
    """Crée deux messages assistants (même duel_group) et streame le duel (T024)."""
    session = deps.session
    duel_group = uuid.uuid4()

    # Branche A = modèle courant de la conversation ; B = modèle challenger.
    msg_a = Message(
        conversation_id=conversation.id, position=next_pos, role=MessageRole.ASSISTANT,
        content="", model_id=conversation.model_id, state=MessageState.INTERRUPTED,
        duel_group=duel_group,
    )
    msg_b = Message(
        conversation_id=conversation.id, position=next_pos + 1, role=MessageRole.ASSISTANT,
        content="", model_id=duel_model_id, state=MessageState.INTERRUPTED,
        duel_group=duel_group,
    )
    session.add_all([msg_a, msg_b])
    await session.flush()

    provider_a = deps.provider
    provider_b = await _resolve_provider(request, settings, session, duel_model_id)

    try:
        async for event_name, data in generate_duel_response(
            deps, conversation, user, question,
            branch_a=(msg_a, conversation.model_id, provider_a),
            branch_b=(msg_b, duel_model_id, provider_b),  # type: ignore[arg-type]
            duel_group=duel_group, is_first_exchange=is_first,
            force_web=force_web,
        ):
            yield ServerSentEvent(event=event_name, data=_json(data))
        conversation.updated_at = utcnow()
        await session.commit()
    except asyncio.CancelledError:
        # Interruption client : les branches non finalisées restent interrompues
        # (partiel conservé), celles déjà terminées gardent leur état.
        for m in (msg_a, msg_b):
            if m.state not in (MessageState.COMPLETE, MessageState.ERROR):
                m.state = MessageState.INTERRUPTED
        await session.commit()
        raise
    except Exception as exc:
        for m in (msg_a, msg_b):
            m.state = MessageState.ERROR
        await session.commit()
        yield ServerSentEvent(
            event="error",
            data=_json({"code": "provider_error", "message": str(exc)[:300]}),
        )


def _json(data: dict[str, object]) -> str:
    import json

    return json.dumps(data, ensure_ascii=False)


async def _guarded_stream(
    request: Request,
    settings: Settings,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    question: str,
    *,
    regenerate: bool,
    duel_model_id: str | None = None,
    deep_search: bool = False,
    force_web: bool = False,
) -> AsyncIterator[ServerSentEvent]:
    lock = _locks(request).setdefault(conversation_id, asyncio.Lock())
    # Refus immédiat si une génération est en cours (contrat 409). Le couple
    # locked()+acquire() est atomique : sur un verrou libre, acquire() ne
    # suspend jamais la coroutine (fast path CPython), aucune autre tâche ne
    # peut s'intercaler. NE PAS remplacer par wait_for(acquire, ~0) : sur un
    # runner chargé le délai expire avant même l'acquisition d'un verrou libre
    # (faux 409 vus en CI Linux).
    if lock.locked():
        raise GenerationInProgressError()
    await lock.acquire()
    try:
        async for event in _stream_events(
            request, settings, conversation_id, user_id, question,
            regenerate=regenerate, duel_model_id=duel_model_id,
            deep_search=deep_search, force_web=force_web,
        ):
            yield event
    finally:
        lock.release()


@router.post("/{conversation_id}/messages")
async def post_message(
    conversation_id: uuid.UUID,
    body: PostMessageIn,
    request: Request,
    session: SessionDep,
    user: CurrentUserDep,
    settings: SettingsDep,
) -> EventSourceResponse:
    conversation = await convo.get_owned_conversation(session, user, conversation_id)
    if len(body.content) > settings.chat_max_question_chars:
        raise AppError("Question trop longue.")
    # Duel et recherche approfondie sont exclusifs (contrat api.md §Chat).
    if body.deep_search and body.duel_model_id is not None:
        raise DeepSearchDuelConflictError()
    # Garde de quota (006, R2) AVANT tout stream/message : si le modèle demandé est
    # payant et que la consommation du mois atteint le quota effectif → 402. En duel,
    # on vérifie les DEUX modèles (le premier payant qui dépasse fait échouer le duel
    # entier — pas de duel partiel, contrat api.md §Garde de quota).
    await quota_service.ensure_within_quota(session, user, conversation.model_id)
    if body.duel_model_id is not None:
        await quota_service.ensure_within_quota(session, user, body.duel_model_id)
    # « Étendre au web » (005) : force_web n'a de sens qu'avec un fournisseur web
    # configuré. On refuse tôt (409 web_unavailable) si aucun n'est disponible —
    # force_web implique l'activation PONCTUELLE (le web_enabled de la conversation
    # n'est PAS requis dans ce cas : le choix explicite prime). L'auto-bascule (sans
    # force_web) reste, elle, silencieuse quand le web est absent (jamais d'erreur).
    if body.force_web:
        web_provider = await _resolve_web_provider(
            request, session, settings, needed=True
        )
        if web_provider is None:
            raise WebUnavailableError()
    lock = _locks(request).setdefault(conversation_id, asyncio.Lock())
    if lock.locked():
        raise GenerationInProgressError()
    return EventSourceResponse(
        _guarded_stream(
            request, settings, conversation.id, user.id, body.content,
            regenerate=False, duel_model_id=body.duel_model_id,
            deep_search=body.deep_search, force_web=body.force_web,
        )
    )


@router.post("/{conversation_id}/regenerate")
async def regenerate(
    conversation_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    user: CurrentUserDep,
    settings: SettingsDep,
) -> EventSourceResponse:
    conversation = await convo.get_owned_conversation(session, user, conversation_id)
    # Garde de quota (006, R2) : régénérer relance le modèle courant — même règle.
    await quota_service.ensure_within_quota(session, user, conversation.model_id)
    lock = _locks(request).setdefault(conversation_id, asyncio.Lock())
    if lock.locked():
        raise GenerationInProgressError()
    return EventSourceResponse(
        _guarded_stream(
            request, settings, conversation.id, user.id, "", regenerate=True
        )
    )


@router.post("/{conversation_id}/duel/choose", status_code=status.HTTP_204_NO_CONTENT)
async def choose_duel(
    conversation_id: uuid.UUID,
    body: DuelChooseIn,
    session: SessionDep,
    user: CurrentUserDep,
) -> Response:
    """Retient une branche de duel : l'autre est supersédée, le modèle bascule."""
    conversation = await convo.get_owned_conversation(session, user, conversation_id)
    await convo.choose_duel_branch(session, conversation, body.message_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
