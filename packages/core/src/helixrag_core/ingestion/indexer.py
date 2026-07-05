"""Indexation transactionnelle d'une version de document (T014, FR-005).

Tout-ou-rien : les embeddings sont calculés puis les Chunk créés dans la même
unité de travail que la DocumentVersion ; si l'embedding échoue à mi-parcours,
l'appelant (pipeline) rollback → zéro chunk, zéro version. La bascule `is_current`
est faite en dernier (l'ancienne version courante repasse à False).

Near-dup (T032/FR-008) : si `collection_id` est fourni, chaque chunk dont le
vecteur est quasi identique (cosinus ≥ seuil) à un chunk déjà servi de la MÊME
collection est marqué `duplicate_of` — stocké mais exclu du service. Sans
`collection_id`, aucun marquage (rétrocompatible).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.ingestion.chunker import ChunkDraft
from helixrag_core.ingestion.dedup import DEFAULT_THRESHOLD, find_near_duplicates
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.document import Chunk, DocumentVersion


async def index_version(
    session: AsyncSession,
    ml: MLClientProtocol,
    *,
    document_id: object,
    version: DocumentVersion,
    drafts: list[ChunkDraft],
    collection_id: uuid.UUID | None = None,
    settings: Settings | None = None,
) -> int:
    """Embed les drafts et crée les Chunk de `version` ; bascule is_current.

    Ne commite PAS : l'appelant contrôle la transaction (tout-ou-rien). Retourne
    le nombre de chunks créés. Si `collection_id` est fourni, marque les near-dups
    (duplicate_of) au seuil `settings.dedup_threshold` (défaut 0.97).
    """
    texts = [draft.text for draft in drafts]
    # Un échec ici (MLClientError) remonte : l'appelant rollback → rien n'est écrit.
    embeddings = await ml.embed_texts(texts, kind="passage") if texts else []

    # Near-dup intra-collection : index → chunk servi existant (FR-008).
    near_dups: dict[int, uuid.UUID] = {}
    if collection_id is not None and embeddings:
        threshold = settings.dedup_threshold if settings is not None else DEFAULT_THRESHOLD
        near_dups = await find_near_duplicates(
            session,
            collection_id=collection_id,
            drafts_with_vectors=list(zip(drafts, embeddings, strict=True)),
            threshold=threshold,
        )

    for position, (draft, embedding) in enumerate(zip(drafts, embeddings, strict=True)):
        session.add(
            Chunk(
                version_id=version.id,
                position=position,
                text=draft.text,
                kind=draft.kind,
                section_path=draft.section_path,
                page=draft.page,
                t0=draft.t0,
                t1=draft.t1,
                lang=draft.lang,
                embedding=embedding,
                # Vecteur visuel SigLIP porté par les chunks image/keyframe (US2).
                image_embedding=draft.image_vector,
                # Near-dup ≥ seuil dans la collection → exclu du service (FR-008).
                duplicate_of=near_dups.get(position),
            )
        )

    # Bascule is_current en dernier : l'ancienne courante du document repasse False.
    await session.execute(
        update(DocumentVersion)
        .where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.id != version.id,
            DocumentVersion.is_current.is_(True),
        )
        .values(is_current=False)
    )
    version.is_current = True
    return len(drafts)


async def current_version_no(
    session: AsyncSession, document_id: object
) -> int:
    """Plus haut version_no existant pour un document (0 si aucun)."""
    result = await session.scalar(
        select(DocumentVersion.version_no)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_no.desc())
        .limit(1)
    )
    return int(result) if result is not None else 0
