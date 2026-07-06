from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from helixrag_core.models import CollectionRole, UserRole
from helixrag_core.models.document import ChunkKind, DocType, DocumentStatus
from helixrag_core.models.source import JobStatus


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: UserRole
    is_active: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    user: UserOut


class UserCreateIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=1024)
    display_name: str | None = Field(default=None, max_length=120)
    role: UserRole = UserRole.MEMBER


class UserPatchIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    role: UserRole | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=1024)


class CollectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class CollectionPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class CollectionOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    member_count: int
    created_at: datetime


class MemberOut(BaseModel):
    user: UserOut
    collection_role: CollectionRole


class MemberPutIn(BaseModel):
    collection_role: CollectionRole = CollectionRole.READER


class HealthOut(BaseModel):
    status: str
    checks: dict[str, bool | None]
    version: str


# ── Ingestion (002) ──────────────────────────────────────────────────────────


class IngestJobOut(BaseModel):
    id: uuid.UUID
    filename: str
    status: JobStatus
    stage: str | None
    progress: float
    error: str | None
    document_id: uuid.UUID | None
    source_id: uuid.UUID
    collection_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class UploadResponse(BaseModel):
    jobs: list[IngestJobOut]


class ConnectorOut(BaseModel):
    slug: str
    title: str
    description: str
    config_schema: dict[str, object]


class CollectionRefOut(BaseModel):
    id: uuid.UUID
    name: str


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: DocType
    status: DocumentStatus
    collection: CollectionRefOut
    locations_count: int
    current_version_no: int | None
    created_at: datetime
    updated_at: datetime


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    total: int


class LocationOut(BaseModel):
    source_name: str
    connector_slug: str
    path: str
    last_seen_at: datetime


class VersionOut(BaseModel):
    version_no: int
    created_at: datetime
    is_current: bool
    content_hash: str


class DocumentDetailOut(DocumentOut):
    meta: dict[str, object]
    locations: list[LocationOut]
    versions: list[VersionOut]


class EntityRefOut(BaseModel):
    name: str
    kind: str


class ChunkOut(BaseModel):
    id: uuid.UUID
    position: int
    kind: ChunkKind
    text: str
    section_path: list[str]
    page: int | None
    t0: float | None
    t1: float | None
    lang: str | None
    summary: str | None
    entities: list[EntityRefOut]
    is_duplicate: bool


class ChunkListOut(BaseModel):
    items: list[ChunkOut]
    total: int


# ── Sources (US3) ────────────────────────────────────────────────────────────


class SourceCreateIn(BaseModel):
    connector_slug: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    collection_id: uuid.UUID
    config: dict[str, object] = Field(default_factory=dict)
    schedule: str | None = Field(default=None, max_length=60)


class SourcePatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    config: dict[str, object] | None = None
    schedule: str | None = Field(default=None, max_length=60)
    status: str | None = Field(default=None)


class SourceRunOut(BaseModel):
    id: uuid.UUID
    started_at: datetime
    finished_at: datetime | None
    status: str
    stats: dict[str, object]
    error: str | None


class SourceOut(BaseModel):
    id: uuid.UUID
    connector_slug: str
    name: str
    collection: CollectionRefOut
    config: dict[str, object]
    schedule: str | None
    status: str
    cursor_summary: str | None
    last_run: SourceRunOut | None
    created_at: datetime


class SyncOut(BaseModel):
    run_id: uuid.UUID


class GDriveAuthorizeIn(BaseModel):
    code: str = Field(min_length=1, max_length=2048)


# ── Retrieval & chat (003) ───────────────────────────────────────────────────


class DocumentRefOut(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: DocType


class PassageOut(BaseModel):
    chunk_id: uuid.UUID
    document: DocumentRefOut
    text: str
    snippet: str
    score: float
    section_path: list[str]
    page: int | None
    t0: float | None
    t1: float | None
    version_no: int


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=8000)
    collection_ids: list[uuid.UUID] | None = None
    limit: int = Field(default=10, ge=1, le=50)


class SearchOut(BaseModel):
    passages: list[PassageOut]
    timings_ms: dict[str, float]


class ConversationCreateIn(BaseModel):
    model_id: str = Field(min_length=1, max_length=80)
    scope_collection_ids: list[uuid.UUID] = Field(default_factory=list)


class ConversationPatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    model_id: str | None = Field(default=None, min_length=1, max_length=80)
    scope_collection_ids: list[uuid.UUID] | None = None
    # Interrupteur web PAR conversation (005) — défaut inchangé si None.
    web_enabled: bool | None = None


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    model_id: str
    scope_collection_ids: list[uuid.UUID]
    updated_at: datetime
    message_count: int
    # Au moins une collection du scope a été supprimée (T020) — le périmètre a
    # rétréci silencieusement (les ids morts sont ignorés par retrieve).
    scope_stale: bool = False
    # Recherche web activée pour cette conversation (005, défaut false).
    web_enabled: bool = False


class CitationOut(BaseModel):
    rank: int
    # Origine (005, R2) : "internal" (corpus) ou "web" (page). chunk_id/document_id
    # sont null pour une citation web ; url/web_title/site le sont pour l'interne.
    origin: str = "internal"
    chunk_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    document_title: str
    doc_type: str
    snippet: str
    section_path: list[str] = Field(default_factory=list)
    page: int | None = None
    t0: float | None = None
    t1: float | None = None
    version_no: int
    was_cited: bool
    # Champs web (renseignés uniquement pour origin=web).
    url: str | None = None
    web_title: str | None = None
    site: str | None = None


class MessageOut(BaseModel):
    id: uuid.UUID
    position: int
    role: str
    content: str
    model_id: str | None
    usage: dict[str, object] | None
    state: str
    duel_group: uuid.UUID | None
    citations: list[CitationOut]


class PostMessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    duel_model_id: str | None = Field(default=None, max_length=80)
    # Mode recherche approfondie (004, FR-009) : plan d'étapes + synthèse citée.
    # Incompatible avec le duel (409 deep_search_duel_conflict).
    deep_search: bool = False
    # « Étendre au web » (005, FR-002) : force la recherche web pour ce message même
    # si la confiance interne suffit. 409 web_unavailable si aucun provider configuré.
    force_web: bool = False


class DuelChooseIn(BaseModel):
    message_id: uuid.UUID


class ModelOut(BaseModel):
    id: str
    provider: str
    label: str
    quality: str
    speed: str
    price_in: float
    price_out: float
    available: bool


class ProviderOut(BaseModel):
    provider: str
    status: str
    verified_at: datetime | None
    base_url: str | None


class ProviderPutIn(BaseModel):
    api_key: str = Field(min_length=1, max_length=4096)
    base_url: str | None = Field(default=None, max_length=300)


class ProviderVerifyOut(BaseModel):
    status: str


# ── Réglages web (005) ───────────────────────────────────────────────────────


class WebSettingsOut(BaseModel):
    """Réglage web expurgé (la clé Brave n'est jamais relue — has_brave_key seul)."""

    provider: str  # "none" | "searxng" | "brave"
    searxng_url: str | None = None
    has_brave_key: bool
    confidence_threshold: float
    max_results: int


class WebSettingsPutIn(BaseModel):
    provider: str = Field(pattern="^(none|searxng|brave)$")
    searxng_url: str | None = Field(default=None, max_length=1024)
    # Write-only (Fernet, provider "brave" dans llm_credentials) — jamais relue.
    brave_api_key: str | None = Field(default=None, min_length=1, max_length=4096)


class WebSettingsTestOut(BaseModel):
    ok: bool
    results: int
    provider: str


class TranscriptSegmentApiOut(BaseModel):
    t0: float | None
    t1: float | None
    text: str
    chunk_id: uuid.UUID


class TranscriptOut(BaseModel):
    segments: list[TranscriptSegmentApiOut]


class AnswerTraceOut(BaseModel):
    message_id: uuid.UUID
    rewritten_queries: list[str]
    candidates: list[dict[str, object]]
    kept: list[str]
    timings_ms: dict[str, float]


# ── Graphe de connaissances (004) ────────────────────────────────────────────


class GraphNodeOut(BaseModel):
    id: uuid.UUID
    kind: str  # "entity" | "document"
    label: str
    degree: int
    entity_kind: str | None = None
    doc_type: str | None = None
    # Communauté Louvain du sous-graphe autorisé (couleur « Communautés » UI).
    community: int | None = None


class GraphEdgeSchemaOut(BaseModel):
    src: uuid.UUID
    dst: uuid.UUID
    relation: str
    weight: float


class GraphOut(BaseModel):
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeSchemaOut]
    truncated: bool
    total_nodes: int


class EntityCore(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    aliases: list[str]
    degree: int


class MentionOut(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    snippet: str
    section_path: list[str]
    page: int | None
    t0: float | None


class DocumentMentionOut(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: str
    mention_count: int


class EntityDetailOut(BaseModel):
    entity: EntityCore
    mentions: list[MentionOut]
    documents: list[DocumentMentionOut]


class TimelineDocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: str


class TimelinePassageOut(BaseModel):
    chunk_id: uuid.UUID
    snippet: str
    section_path: list[str]
    page: int | None
    t0: float | None


class TimelineItemOut(BaseModel):
    date: datetime
    date_source: str  # "source" | "ingestion"
    document: TimelineDocumentOut
    passages: list[TimelinePassageOut]


class TimelineOut(BaseModel):
    items: list[TimelineItemOut]


class RelatedReasonOut(BaseModel):
    type: str
    detail: str


class RelatedDocumentOut(BaseModel):
    document: TimelineDocumentOut
    strength: float
    reasons: list[RelatedReasonOut]


class RelatedOut(BaseModel):
    items: list[RelatedDocumentOut]


class PassageRefOut(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    snippet: str


class ContradictionPairOut(BaseModel):
    a: PassageRefOut
    b: PassageRefOut
    justification: str


class ContradictionsOut(BaseModel):
    pairs: list[ContradictionPairOut]
    judged_candidates: int
    model_id: str | None


class GraphExtractIn(BaseModel):
    collection_id: uuid.UUID | None = None
    # Ré-extraction : ignore le marqueur entities_enriched (après changement de
    # modèle ou correction du pipeline).
    force: bool = False


class GraphExtractOut(BaseModel):
    jobs: list[IngestJobOut]


# ── Administration & quotas (006) ────────────────────────────────────────────


class VolumesOut(BaseModel):
    documents: int
    chunks: int
    entities: int
    conversations: int
    users: int


class CostByProviderOut(BaseModel):
    provider: str
    month_usd: float


class CostByModelOut(BaseModel):
    model_id: str
    month_usd: float
    messages: int


class CostsOut(BaseModel):
    month_usd: float
    total_usd: float
    by_provider: list[CostByProviderOut]
    by_model: list[CostByModelOut]


class TopDocumentOut(BaseModel):
    id: str
    title: str
    citations: int


class RecentQuestionOut(BaseModel):
    content: str
    created_at: datetime
    model_id: str | None


class QualityOut(BaseModel):
    no_source_rate_30d: float
    top_documents: list[TopDocumentOut]
    recent_questions: list[RecentQuestionOut]


class HealthStatsOut(BaseModel):
    api: bool
    ml: bool
    ollama: bool
    pending_jobs: int
    sources_in_error: int


class UserConsumptionOut(BaseModel):
    id: str
    email: str
    month_cost_usd: float
    quota_usd: float | None


class AdminStatsOut(BaseModel):
    volumes: VolumesOut
    costs: CostsOut
    quality: QualityOut
    health: HealthStatsOut
    users: list[UserConsumptionOut]


class QuotaOut(BaseModel):
    default_monthly_usd: float | None


class QuotaPutIn(BaseModel):
    default_monthly_usd: float | None = Field(default=None, ge=0.0)


class UserQuotaPutIn(BaseModel):
    # null = hérite du quota global.
    monthly_usd: float | None = Field(default=None, ge=0.0)


class DemoSeedOut(BaseModel):
    jobs: list[IngestJobOut]
