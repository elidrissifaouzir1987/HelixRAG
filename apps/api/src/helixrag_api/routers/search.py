"""POST /search — recherche hybride sans LLM (débogage / panneau recherche).

Scope collections = intersection des collections visibles de l'utilisateur avec les
`collection_ids` demandés (SC-005, appliqué DANS la requête via retrieve()).
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from helixrag_api.deps import CurrentUserDep, SessionDep, SettingsDep
from helixrag_api.schemas import DocumentRefOut, PassageOut, SearchIn, SearchOut
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.retrieval import select_search_backend
from helixrag_core.retrieval.service import retrieve

router = APIRouter(prefix="/search", tags=["search"])


@router.post("")
async def search(
    body: SearchIn,
    request: Request,
    session: SessionDep,
    user: CurrentUserDep,
    settings: SettingsDep,
) -> SearchOut:
    ml: MLClientProtocol = request.app.state.ml_client
    backend = select_search_backend(session, settings.database_url)
    # limit du panneau recherche : borne le nombre de passages retenus.
    scoped_settings = settings.model_copy(
        update={"retrieval_max_passages": body.limit}
    )
    result = await retrieve(
        session,
        backend,
        ml,
        scoped_settings,
        query=body.query,
        user=user,
        scope_collection_ids=body.collection_ids,
    )
    return SearchOut(
        passages=[
            PassageOut(
                chunk_id=p.chunk_id,
                document=DocumentRefOut(
                    id=p.document_id, title=p.document_title, doc_type=p.doc_type
                ),
                text=p.text,
                snippet=p.snippet,
                score=p.score,
                section_path=p.section_path,
                page=p.page,
                t0=p.t0,
                t1=p.t1,
                version_no=p.version_no,
            )
            for p in result.passages
        ],
        timings_ms=result.trace.timings_ms,
    )
