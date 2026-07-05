"""Éval RAG de non-régression (R8, FR-016, SC-001/002).

Deux modes :

- `--structural` (CI, déterministe, FakeML/FakeChatProvider) : sème un corpus contrôlé
  couvrant les questions « in_corpus » du dataset, exécute le pipeline complet
  (retrieve → prompt cité → stream fake) et vérifie les INVARIANTS structurels :
  * chaque question in-corpus retrouve ≥1 passage et produit des citations résolues
    (100 % des [n] affichés pointent un passage réel — zéro citation cassée) ;
  * chaque question hors corpus emprunte le chemin « aucune source » (FR-002).
  Code retour non-zéro si un invariant casse.

- mode réel (embeddings live) : interroge l'API locale (`/search` puis chat SSE) pour
  mesurer le RAPPEL des sources sur le vrai corpus démo. Documenté ci-dessous ; NON
  exécuté ici (dépend d'un serveur + Ollama en marche).

Usage :
    uv run python eval/run_eval.py --structural
    uv run python eval/run_eval.py            # mode réel (API locale requise)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass
from pathlib import Path

DATASET = Path(__file__).parent / "dataset.jsonl"
RECALL_THRESHOLD = 0.80  # SC-001
NO_SOURCE_THRESHOLD = 1.0  # SC-002 : 100 % des hors-corpus


@dataclass(frozen=True)
class QA:
    id: str
    question: str
    expected_doc: str | None
    answer_keywords: list[str]
    in_corpus: bool


def load_dataset() -> list[QA]:
    rows: list[QA] = []
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        rows.append(
            QA(
                id=d["id"],
                question=d["question"],
                expected_doc=d.get("expected_doc"),
                answer_keywords=d.get("answer_keywords", []),
                in_corpus=d["in_corpus"],
            )
        )
    return rows


# Corpus contrôlé pour le mode structurel : un passage par question in-corpus,
# dont le texte contient les mots-clés attendus (le FakeML score par recouvrement).
_STRUCTURAL_CORPUS: dict[str, str] = {
    "q01": "Pour installer ollama telechargez le binaire officiel puis lancez le service",
    "q02": "Le produit OMN-1005 est actuellement en stock et disponible a la vente",
    "q03": "La plateforme utilise le modele d embeddings BGE-M3 multilingue",
    "q04": "Le reranker BGE-reranker cross-encoder reclasse les passages sur GPU",
    "q05": "Les citations sont construites cote serveur a partir des passages numerotes",
    "q06": "Postgres avec pgvector est la source de verite unique des donnees",
    "q07": "La fusion RRF des resultats de recherche combine les listes par rang",
    "q08": "Le seuil de confiance du retrieval vaut 0.3 par defaut apres rerank",
    "q09": "Les fournisseurs supportes sont anthropic openai google et ollama local",
    "q10": "Les cles API sont chiffrees fernet au repos et write-only jamais relues",
    "q11": "L expansion de graphe tire les chunks voisins via les entites partagees a un saut",
    "q12": "Le scope des collections est applique dans la requete de recherche stricte",
    "q13": "Quand aucune source ne couvre la question la reponse le dit explicite",
    "q14": "Le flux de reponse est transmis en SSE streaming mot a mot au client",
    "q15": "Un flux interrompu laisse un message interrompue avec le partiel relancable",
}


async def run_structural() -> int:
    # Imports locaux : le workspace doit être synchronisé.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/core/src"))

    from sqlalchemy import select

    from helixrag_core.chat.citations import parse_cited_ranks
    from helixrag_core.chat.service import ChatDeps, generate_response
    from helixrag_core.config import Settings

    # Seed helper (réutilise la logique des tests, réimplémentée sans pytest).
    from helixrag_core.db import (
        Base,
        create_db_engine,
        create_session_factory,
        utcnow,
    )
    from helixrag_core.llm.chat import FakeChatProvider
    from helixrag_core.ml.client import FakeMLClient
    from helixrag_core.models import (
        Collection,
        Document,
        DocumentLocation,
        DocumentStatus,
        DocumentVersion,
        Source,
        User,
        UserRole,
    )
    from helixrag_core.models.chat import (
        Citation,
        Conversation,
        ConversationStatus,
        Message,
        MessageRole,
        MessageState,
    )
    from helixrag_core.models.document import Chunk, ChunkKind, DocType
    from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend
    from helixrag_core.security import hash_password

    settings = Settings(
        _env_file=None,
        env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        jwt_secret="eval-secret-key-of-sufficient-length-000",
        admin_email="eval@omniscia.dev",
        admin_password="eval-password-123",
        # Seuil calibré pour ce corpus synthétique : les questions in-corpus partagent
        # plusieurs mots-clés spécifiques (score de recouvrement élevé), les questions
        # hors sujet ne partagent que des mots vides (sous le seuil → aucune source).
        retrieval_min_score=0.12,
    )
    engine = create_db_engine(settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = create_session_factory(engine)

    dataset = load_dataset()
    recall_hits = 0
    recall_total = 0
    no_source_ok = 0
    no_source_total = 0
    broken_citations = 0
    failures: list[str] = []

    async with factory() as session:
        admin = User(
            email=settings.admin_email, password_hash=hash_password("x-password-123"),
            display_name="eval", role=UserRole.ADMIN,
        )
        session.add(admin)
        collection = Collection(name="Corpus démo")
        session.add(collection)
        await session.flush()
        source = Source(
            connector_slug="upload", name="eval", collection_id=collection.id,
            config={}, status="active",  # type: ignore[arg-type]
        )
        session.add(source)
        await session.flush()
        document = Document(
            content_hash="evalhash", title="Corpus", doc_type=DocType.TEXT,
            meta={}, status=DocumentStatus.ACTIVE,
        )
        session.add(document)
        await session.flush()
        session.add(
            DocumentLocation(
                document_id=document.id, source_id=source.id, path="/c",
                first_seen_at=utcnow(), last_seen_at=utcnow(),
            )
        )
        version = DocumentVersion(
            document_id=document.id, version_no=1, content_hash="evalhash",
            blob_key="k", is_current=True, extracted_meta={},
        )
        session.add(version)
        await session.flush()
        for i, text in enumerate(_STRUCTURAL_CORPUS.values()):
            session.add(
                Chunk(
                    version_id=version.id, position=i, text=text, kind=ChunkKind.TEXT,
                    section_path=["Corpus"],
                    embedding=_vec(text),
                )
            )
        await session.flush()

        provider = FakeChatProvider()
        for qa in dataset:
            conversation = Conversation(
                owner_id=admin.id, title="t", model_id="fake",
                scope_collection_ids=[], status=ConversationStatus.ACTIVE,
            )
            session.add(conversation)
            await session.flush()
            assistant = Message(
                conversation_id=conversation.id, position=1, role=MessageRole.ASSISTANT,
                content="", model_id="fake", state=MessageState.INTERRUPTED,
            )
            session.add(assistant)
            await session.flush()

            deps = ChatDeps(
                session=session, backend=SqliteSearchBackend(session),
                ml=FakeMLClient(), settings=settings, provider=provider,
                aux_provider=provider,
            )
            answer_text = ""
            citations_payload: list[dict] = []
            async for event, data in generate_response(
                deps, conversation, admin, qa.question,
                assistant_message=assistant, is_first_exchange=True,
            ):
                if event == "delta":
                    answer_text += str(data.get("text", ""))
                elif event == "citations":
                    citations_payload = data.get("passages", [])  # type: ignore[assignment]

            persisted = list(
                await session.scalars(
                    select(Citation).where(Citation.message_id == assistant.id)
                )
            )
            available_ranks = {c.rank for c in persisted}
            cited = parse_cited_ranks(answer_text)
            # Invariant SC-001 : tout [n] AFFICHÉ pointe un passage réel.
            if cited - available_ranks:
                broken_citations += 1
                failures.append(f"{qa.id}: citation cassée {cited - available_ranks}")

            if qa.in_corpus:
                recall_total += 1
                if citations_payload:
                    recall_hits += 1
                else:
                    failures.append(f"{qa.id}: aucun passage retrouvé (in_corpus)")
            else:
                no_source_total += 1
                if not citations_payload and "aucune source" in answer_text.lower():
                    no_source_ok += 1
                else:
                    failures.append(f"{qa.id}: hors-corpus mais source proposée")

    await engine.dispose()

    recall = recall_hits / recall_total if recall_total else 0.0
    no_source = no_source_ok / no_source_total if no_source_total else 1.0
    print("== Eval structurelle (FakeML/FakeLLM) ==")
    print(f"Rappel des sources (in_corpus) : {recall:.0%} ({recall_hits}/{recall_total})")
    print(f"Chemin 'aucune source' (hors corpus) : {no_source:.0%} "
          f"({no_source_ok}/{no_source_total})")
    print(f"Citations cassees : {broken_citations} (doit etre 0)")
    for f in failures:
        print(f"  ! {f}")

    ok = (
        recall >= RECALL_THRESHOLD
        and no_source >= NO_SOURCE_THRESHOLD
        and broken_citations == 0
    )
    print("RESULTAT :", "OK" if ok else "ECHEC")
    return 0 if ok else 1


def _vec(text: str) -> list[float]:
    from helixrag_core.ml.client import deterministic_vector

    return deterministic_vector(text)


def run_real() -> int:
    print(
        "Mode reel (rappel sur embeddings live) - NON execute ici.\n"
        "Pre-requis : API sur http://127.0.0.1:8000, ml-inference 8100, Ollama.\n"
        "Procedure documentee :\n"
        "  1. Ingerer le corpus demo (uploads) dans une collection.\n"
        "  2. Pour chaque question du dataset, POST /api/v1/search et verifier que\n"
        "     `expected_doc` figure dans les passages (rappel des sources, SC-001).\n"
        "  3. Creer une conversation, POST le message en SSE, verifier que 100% des\n"
        "     [n] du texte final resolvent (event citations_final inclus dans citations).\n"
        "  4. Pour les 5 questions hors corpus, verifier la mention explicite\n"
        "     d'absence de source (SC-002).\n"
        "  Seuils : rappel >= 80%, citations resolues 100%, absence de source 100%."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Éval RAG 003")
    parser.add_argument(
        "--structural", action="store_true",
        help="Mode déterministe CI (FakeML/FakeLLM, invariants citations + seuils)",
    )
    args = parser.parse_args()
    if args.structural:
        return asyncio.run(run_structural())
    return run_real()


if __name__ == "__main__":
    raise SystemExit(main())
