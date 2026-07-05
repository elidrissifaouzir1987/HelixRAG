"""Détection de contradictions (T005, FR-007, R2, SC-002).

- Paire plantée contradictoire (dans la bande de similarité) → détectée, arête créée.
- Paire compatible → verdict négatif mémorisé, absente du résultat.
- Idempotence : une paire déjà jugée n'est JAMAIS rejugée (le Fake compte ses appels).
- Sans provider → LLMRequiredError (409 llm_required).
- Permissions : candidats limités aux collections autorisées.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import helixrag_core.models  # noqa: F401
from helixrag_core.config import Settings
from helixrag_core.db import Base, create_db_engine, create_session_factory, utcnow
from helixrag_core.errors import LLMRequiredError
from helixrag_core.graph import contradictions
from helixrag_core.models.collection import (
    Collection,
    CollectionMember,
    CollectionRole,
)
from helixrag_core.models.document import (
    Chunk,
    DocType,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.entity import GraphEdge
from helixrag_core.models.graph import ContradictionVerdict
from helixrag_core.models.source import Source
from helixrag_core.models.user import User, UserRole

pytestmark = pytest.mark.asyncio

_DIM = 1024


def _settings() -> Settings:
    return Settings(
        _env_file=None, env="test", database_url="sqlite+aiosqlite://",
        jwt_secret="test-secret-key-of-sufficient-length-42",
        admin_email="a@test.dev", admin_password="admin-password-123",
    )


def _vector(base: float, angle_deg: float) -> list[float]:
    """Vecteur 2D plongé en dimension _DIM (reste à zéro) pour un cosinus contrôlé.

    Deux vecteurs d'angles a et b ont pour cosinus cos(a-b).
    """
    rad = math.radians(angle_deg)
    vec = [0.0] * _DIM
    vec[0] = base * math.cos(rad)
    vec[1] = base * math.sin(rad)
    return vec


class _JudgeLLM:
    """FakeLLM de jugement : contradictoire ssi les DEUX passages contiennent le
    mot-clé « CONTRADICTION » ; compte ses appels (idempotence)."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    async def complete_json(self, *, system: str, user: str, schema_hint: str) -> dict[str, Any]:
        self.calls.append({"system": system, "user": user, "schema_hint": schema_hint})
        is_contra = user.count("CONTRADICTION") >= 2
        return {
            "contradictoire": is_contra,
            "justification": "Dates opposées" if is_contra else "Compatibles",
        }


@pytest_asyncio.fixture
async def session(tmp_path: Path) -> AsyncIterator[AsyncSession]:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'contra.sqlite3').as_posix()}"
    engine = create_db_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = create_session_factory(engine)
    async with factory() as db_session:
        yield db_session
    await engine.dispose()


async def _collection(session: AsyncSession, name: str) -> Collection:
    coll = Collection(name=name)
    session.add(coll)
    await session.flush()
    return coll


async def _admin(session: AsyncSession) -> User:
    u = User(
        email="admin@x", display_name="a", password_hash="x",
        role=UserRole.ADMIN, is_active=True,
    )
    session.add(u)
    await session.flush()
    return u


async def _member(session: AsyncSession, email: str, *colls: Collection) -> User:
    user = User(
        email=email, display_name=email, password_hash="x",
        role=UserRole.MEMBER, is_active=True,
    )
    session.add(user)
    await session.flush()
    for c in colls:
        session.add(
            CollectionMember(
                collection_id=c.id, user_id=user.id,
                collection_role=CollectionRole.READER,
            )
        )
    await session.flush()
    return user


async def _doc_with_chunk(
    session: AsyncSession,
    *,
    collection: Collection,
    title: str,
    text: str,
    embedding: list[float],
) -> tuple[Document, Chunk]:
    source = Source(
        connector_slug="folder", name=f"s-{uuid.uuid4().hex[:6]}",
        collection_id=collection.id,
    )
    session.add(source)
    await session.flush()
    doc = Document(
        content_hash=uuid.uuid4().hex, title=title, doc_type=DocType.TEXT,
        status=DocumentStatus.ACTIVE,
    )
    session.add(doc)
    await session.flush()
    version = DocumentVersion(
        document_id=doc.id, version_no=1, content_hash=doc.content_hash,
        blob_key="k", is_current=True,
    )
    session.add(version)
    await session.flush()
    chunk = Chunk(version_id=version.id, position=0, text=text, embedding=embedding)
    session.add(chunk)
    await session.flush()
    now = utcnow()
    session.add(
        DocumentLocation(
            document_id=doc.id, source_id=source.id, path=f"/{title}",
            first_seen_at=now, last_seen_at=now,
        )
    )
    await session.flush()
    return doc, chunk


# ── SC-002 : contradiction plantée détectée, compatible refusée ──────────────


async def test_planted_contradiction_detected_and_edge_created(
    session: AsyncSession,
) -> None:
    coll = await _collection(session, "A")
    # Similarité ~0.87 (angle 30°) → dans la bande [0.75 ; 0.97].
    target, _ = await _doc_with_chunk(
        session, collection=coll, title="Rapport",
        text="Le lancement a eu lieu en 2020. CONTRADICTION",
        embedding=_vector(1.0, 0.0),
    )
    await _doc_with_chunk(
        session, collection=coll, title="Note",
        text="Le lancement a eu lieu en 2022. CONTRADICTION",
        embedding=_vector(1.0, 30.0),
    )
    admin = await _admin(session)
    await session.commit()

    llm = _JudgeLLM()
    result = await contradictions.detect_contradictions(
        session, admin, target.id, settings=_settings(),
        provider=llm, model_id="fake:1",
    )
    await session.commit()

    assert len(result.pairs) == 1
    assert result.judged_candidates == 1
    assert result.pairs[0].justification == "Dates opposées"
    # Arête contredit créée.
    edge = await session.scalar(
        select(GraphEdge).where(GraphEdge.relation == "contredit")
    )
    assert edge is not None
    assert edge.meta.get("justification") == "Dates opposées"
    # Verdict positif mémorisé.
    verdict = await session.scalar(select(ContradictionVerdict))
    assert verdict is not None and verdict.verdict is True


async def test_compatible_pair_recorded_negative_not_returned(
    session: AsyncSession,
) -> None:
    coll = await _collection(session, "A")
    target, _ = await _doc_with_chunk(
        session, collection=coll, title="A", text="Sujet identique compatible",
        embedding=_vector(1.0, 0.0),
    )
    await _doc_with_chunk(
        session, collection=coll, title="B", text="Sujet identique complémentaire",
        embedding=_vector(1.0, 30.0),
    )
    admin = await _admin(session)
    await session.commit()

    llm = _JudgeLLM()
    result = await contradictions.detect_contradictions(
        session, admin, target.id, settings=_settings(), provider=llm,
    )
    await session.commit()

    assert result.pairs == []
    assert result.judged_candidates == 1
    # Verdict négatif mémorisé.
    verdict = await session.scalar(select(ContradictionVerdict))
    assert verdict is not None and verdict.verdict is False
    # Aucune arête contredit.
    assert await session.scalar(
        select(func.count()).select_from(GraphEdge).where(GraphEdge.relation == "contredit")
    ) == 0


async def test_already_judged_pair_never_rejudged(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    target, _ = await _doc_with_chunk(
        session, collection=coll, title="A",
        text="Fait A. CONTRADICTION", embedding=_vector(1.0, 0.0),
    )
    await _doc_with_chunk(
        session, collection=coll, title="B",
        text="Fait opposé. CONTRADICTION", embedding=_vector(1.0, 30.0),
    )
    admin = await _admin(session)
    await session.commit()

    llm = _JudgeLLM()
    first = await contradictions.detect_contradictions(
        session, admin, target.id, settings=_settings(), provider=llm,
    )
    await session.commit()
    assert first.judged_candidates == 1
    assert len(llm.calls) == 1

    # Second appel : la paire est déjà en base → aucun nouvel appel LLM.
    second = await contradictions.detect_contradictions(
        session, admin, target.id, settings=_settings(), provider=llm,
    )
    await session.commit()
    assert second.judged_candidates == 0
    assert len(llm.calls) == 1  # inchangé
    # Le verdict positif est tout de même renvoyé (paire toujours contradictoire).
    assert len(second.pairs) == 1


async def test_similar_but_out_of_band_pair_not_candidate(
    session: AsyncSession,
) -> None:
    coll = await _collection(session, "A")
    # Angle 5° → cosinus ≈ 0.996 > 0.97 (near-dup, hors bande).
    target, _ = await _doc_with_chunk(
        session, collection=coll, title="A",
        text="Presque identique. CONTRADICTION", embedding=_vector(1.0, 0.0),
    )
    await _doc_with_chunk(
        session, collection=coll, title="B",
        text="Presque identique. CONTRADICTION", embedding=_vector(1.0, 5.0),
    )
    admin = await _admin(session)
    await session.commit()

    llm = _JudgeLLM()
    result = await contradictions.detect_contradictions(
        session, admin, target.id, settings=_settings(), provider=llm,
    )
    assert result.judged_candidates == 0
    assert llm.calls == []


async def test_no_provider_raises_llm_required(session: AsyncSession) -> None:
    coll = await _collection(session, "A")
    target, _ = await _doc_with_chunk(
        session, collection=coll, title="A", text="x", embedding=_vector(1.0, 0.0)
    )
    admin = await _admin(session)
    await session.commit()

    # settings.enrichment_llm None + provider None → LLMRequiredError.
    with pytest.raises(LLMRequiredError):
        await contradictions.detect_contradictions(
            session, admin, target.id, settings=_settings(), provider=None,
        )


async def test_candidates_limited_to_authorized_collections(
    session: AsyncSession,
) -> None:
    coll_a = await _collection(session, "A")
    coll_b = await _collection(session, "B")
    # Document cible en A (membre a accès).
    target, _ = await _doc_with_chunk(
        session, collection=coll_a, title="Target",
        text="Fait. CONTRADICTION", embedding=_vector(1.0, 0.0),
    )
    # Contradicteur potentiel en B (NON autorisé) → jamais jugé.
    await _doc_with_chunk(
        session, collection=coll_b, title="HiddenContra",
        text="Fait opposé. CONTRADICTION", embedding=_vector(1.0, 30.0),
    )
    member_a = await _member(session, "a@x", coll_a)
    await session.commit()

    llm = _JudgeLLM()
    result = await contradictions.detect_contradictions(
        session, member_a, target.id, settings=_settings(), provider=llm,
    )
    # Aucun candidat visible dans A (le seul contradicteur est en B).
    assert result.judged_candidates == 0
    assert result.pairs == []
