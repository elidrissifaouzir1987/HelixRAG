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
