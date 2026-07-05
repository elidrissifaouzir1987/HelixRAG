"""Routes viewer : blob inline sécurisé, permissions (SC-005), transcript."""

from __future__ import annotations

import pytest
from chat_seed import add_member, make_collection, make_user, seed_document
from conftest import bearer, create_user_api, login_token
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from helixrag_core.models.document import DocumentVersion

pytestmark = pytest.mark.asyncio


async def _seed_blob_document(app: FastAPI, collection_name: str, member_email: str):
    """Seed un document + blob, membre autorisé sur la collection."""
    blob_store = app.state.blob_store
    blob_key = await blob_store.put(b"%PDF-1.4 contenu de test")
    async with app.state.session_factory() as session:
        member = await make_user(session, member_email)
        collection = await make_collection(session, collection_name)
        await add_member(session, collection, member)
        doc, _ = await seed_document(
            session, collection, title="rapport.pdf", chunks=["texte du rapport"]
        )
        # Attache la clé blob à la version courante.
        version = await session.scalar(
            select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
        )
        version.blob_key = blob_key
        await session.commit()
        return str(doc.id), version.version_no


async def test_blob_served_inline_for_authorized(client: AsyncClient, app: FastAPI) -> None:
    doc_id, version_no = await _seed_blob_document(app, "Docs", "viewer-ok@test.dev")
    token = await login_token(client, "viewer-ok@test.dev")
    resp = await client.get(
        f"/api/v1/documents/{doc_id}/versions/{version_no}/blob", headers=bearer(token)
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/pdf")
    assert "inline" in resp.headers["content-disposition"]
    assert resp.content == b"%PDF-1.4 contenu de test"


async def test_blob_forbidden_for_outsider_returns_404(
    client: AsyncClient, app: FastAPI
) -> None:
    doc_id, version_no = await _seed_blob_document(app, "Privé", "viewer-owner@test.dev")
    # Un autre membre, non rattaché à la collection, ne voit pas le blob (SC-005).
    admin = await login_token(client)
    await create_user_api(client, admin, email="viewer-outsider@test.dev")
    outsider = await login_token(client, "viewer-outsider@test.dev")
    resp = await client.get(
        f"/api/v1/documents/{doc_id}/versions/{version_no}/blob", headers=bearer(outsider)
    )
    assert resp.status_code == 404


async def test_transcript_empty_for_text_document(
    client: AsyncClient, app: FastAPI
) -> None:
    doc_id, version_no = await _seed_blob_document(app, "Média", "viewer-tr@test.dev")
    token = await login_token(client, "viewer-tr@test.dev")
    resp = await client.get(
        f"/api/v1/documents/{doc_id}/versions/{version_no}/transcript",
        headers=bearer(token),
    )
    assert resp.status_code == 200
    # Document texte : aucun segment AV.
    assert resp.json()["segments"] == []
