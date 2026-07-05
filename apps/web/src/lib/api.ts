import { ApiError, messageForCode } from './errors';
import { strings } from './strings';
import type {
  AdminQuotaOut,
  AdminStatsOut,
  CollectionOut,
  ChunkOut,
  ConnectorOut,
  ContradictionsOut,
  ConversationCreateInput,
  ConversationOut,
  DemoSeedOut,
  DocType,
  DocumentDetailOut,
  DocumentOut,
  DocumentStatus,
  EntityDetailOut,
  EntityKind,
  ExtractOut,
  GraphOut,
  IngestJobOut,
  IngestJobStatus,
  MemberOut,
  MessageOut,
  ModelOut,
  Paginated,
  ProviderId,
  ProviderOut,
  ProviderUpsertInput,
  ProviderVerifyOut,
  RelatedOut,
  Role,
  SearchResultOut,
  SessionOut,
  SourceCreateInput,
  SourceOut,
  SourceRunOut,
  SourceUpdateInput,
  TimelineOut,
  TranscriptOut,
  UserOut,
  WebSettingsInput,
  WebSettingsOut,
  WebSettingsTestOut,
} from './types';

/**
 * Client REST typé pour /api/v1 (contrats 001-socle).
 *
 * - Access token gardé EN MÉMOIRE uniquement (jamais localStorage).
 * - Cookie refresh httpOnly géré par le serveur → credentials: 'include'.
 * - Sur 401 : UNE tentative de refresh mutualisée (les requêtes concurrentes
 *   attendent la même promesse), puis rejeu de la requête ; sinon déconnexion.
 * - Enveloppe d'erreur {"error": {"code", "message"}} (R8) → ApiError avec
 *   message français mappé par code.
 */

const BASE_URL = '/api/v1';

let accessToken: string | null = null;
let refreshPromise: Promise<SessionOut | null> | null = null;

interface ApiHandlers {
  /** Appelé quand un refresh silencieux réussit (nouveau token + user). */
  onSessionRefreshed?: (session: SessionOut) => void;
  /** Appelé quand la session est définitivement expirée/révoquée. */
  onSessionExpired?: () => void;
}

let handlers: ApiHandlers = {};

export function configureApi(next: ApiHandlers): void {
  handlers = { ...handlers, ...next };
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

async function toApiError(response: Response): Promise<ApiError> {
  let code = 'unknown';
  let serverMessage: string | undefined;
  try {
    const body: unknown = await response.clone().json();
    if (body && typeof body === 'object' && 'error' in body) {
      const err = (body as { error?: { code?: unknown; message?: unknown } }).error;
      if (err && typeof err.code === 'string') code = err.code;
      if (err && typeof err.message === 'string') serverMessage = err.message;
    }
  } catch {
    // corps non JSON : on garde le code générique
  }
  return new ApiError(code, response.status, messageForCode(code, serverMessage));
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  /** true pour les routes d'auth : un 401 ne doit pas déclencher de refresh. */
  skipRefresh?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, skipRefresh = false } = options;
  // Multipart : le navigateur pose lui-même le Content-Type (avec boundary),
  // ne JAMAIS le définir manuellement pour un FormData.
  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      credentials: 'include',
      headers: {
        ...(body !== undefined && !isFormData ? { 'Content-Type': 'application/json' } : {}),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: isFormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError('network', 0, strings.errors.network);
  }

  if (response.status === 401 && !skipRefresh) {
    const session = await refreshSession();
    if (session) {
      return request<T>(path, { ...options, skipRefresh: true });
    }
    handlers.onSessionExpired?.();
    throw await toApiError(response);
  }

  if (!response.ok) {
    throw await toApiError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

/**
 * Rafraîchit la session via le cookie httpOnly. Mutualisé : tous les appels
 * concurrents partagent la même promesse. Retourne null si la session est morte.
 */
export function refreshSession(): Promise<SessionOut | null> {
  refreshPromise ??= (async () => {
    try {
      const response = await fetch(`${BASE_URL}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
      });
      if (!response.ok) return null;
      const session = (await response.json()) as SessionOut;
      accessToken = session.access_token;
      handlers.onSessionRefreshed?.(session);
      return session;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

/** Construit une query string en ignorant les valeurs vides/absentes. */
function toQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : '';
}

export type ListDocumentsParams = {
  doc_type?: DocType;
  source_id?: string;
  collection_id?: string;
  status?: DocumentStatus;
  q?: string;
  limit?: number;
  offset?: number;
};

/** Paramètres de GET /graph (004-graphe). */
export type GraphParams = {
  entity_kind?: EntityKind;
  collection_id?: string;
  q?: string;
  limit?: number;
};

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<SessionOut>('/auth/login', {
      method: 'POST',
      body: { email, password },
      skipRefresh: true,
    }),
  refresh: (): Promise<SessionOut | null> => refreshSession(),
  logout: () => request<void>('/auth/logout', { method: 'POST', skipRefresh: true }),
  me: () => request<UserOut>('/auth/me'),

  // Users (admin)
  listUsers: () => request<UserOut[]>('/users'),
  createUser: (input: { email: string; password: string; display_name?: string; role?: Role }) =>
    request<UserOut>('/users', { method: 'POST', body: input }),
  updateUser: (
    id: string,
    input: { display_name?: string; role?: Role; is_active?: boolean; password?: string },
  ) => request<UserOut>(`/users/${id}`, { method: 'PATCH', body: input }),

  // Collections
  listCollections: () => request<CollectionOut[]>('/collections'),
  createCollection: (input: { name: string; description?: string }) =>
    request<CollectionOut>('/collections', { method: 'POST', body: input }),
  updateCollection: (id: string, input: { name?: string; description?: string }) =>
    request<CollectionOut>(`/collections/${id}`, { method: 'PATCH', body: input }),
  deleteCollection: (id: string) => request<void>(`/collections/${id}`, { method: 'DELETE' }),
  listMembers: (id: string) => request<MemberOut[]>(`/collections/${id}/members`),
  upsertMember: (collectionId: string, userId: string, collectionRole?: string) =>
    request<void>(`/collections/${collectionId}/members/${userId}`, {
      method: 'PUT',
      body: { collection_role: collectionRole ?? null },
    }),
  removeMember: (collectionId: string, userId: string) =>
    request<void>(`/collections/${collectionId}/members/${userId}`, { method: 'DELETE' }),

  // Uploads (002) — multipart, un job d'ingestion par fichier
  uploadFiles: (collectionId: string, files: File[]) => {
    const form = new FormData();
    form.append('collection_id', collectionId);
    for (const file of files) form.append('files', file);
    return request<{ jobs: IngestJobOut[] }>('/uploads', { method: 'POST', body: form });
  },

  // File d'ingestion (002)
  listIngestJobs: (params: { status?: IngestJobStatus; collection_id?: string } = {}) =>
    request<IngestJobOut[]>(`/ingest/jobs${toQuery(params)}`),
  retryIngestJob: (id: string) =>
    request<IngestJobOut>(`/ingest/jobs/${id}/retry`, { method: 'POST' }),

  // Documents / Bibliothèque (002)
  listDocuments: (params: ListDocumentsParams = {}) =>
    request<Paginated<DocumentOut>>(`/documents${toQuery(params)}`),
  getDocument: (id: string) => request<DocumentDetailOut>(`/documents/${id}`),
  listChunks: (
    documentId: string,
    params: { version_no?: number; limit?: number; offset?: number } = {},
  ) => request<Paginated<ChunkOut>>(`/documents/${documentId}/chunks${toQuery(params)}`),

  // Sources / connecteurs (002)
  listConnectors: () => request<ConnectorOut[]>('/connectors'),
  listSources: () => request<SourceOut[]>('/sources'),
  createSource: (input: SourceCreateInput) =>
    request<SourceOut>('/sources', { method: 'POST', body: input }),
  updateSource: (id: string, input: SourceUpdateInput) =>
    request<SourceOut>(`/sources/${id}`, { method: 'PATCH', body: input }),
  deleteSource: (id: string) => request<void>(`/sources/${id}`, { method: 'DELETE' }),
  syncSource: (id: string) =>
    request<{ run_id: string }>(`/sources/${id}/sync`, { method: 'POST' }),
  listSourceRuns: (id: string, params: { limit?: number } = {}) =>
    request<SourceRunOut[]>(`/sources/${id}/runs${toQuery(params)}`),
  authorizeGdrive: (id: string, code: string) =>
    request<void>(`/sources/${id}/gdrive/authorize`, { method: 'POST', body: { code } }),

  // 003-retrieval-chat — recherche, conversations, catalogue de modèles.
  search: (input: { query: string; collection_ids?: string[]; limit?: number }) =>
    request<SearchResultOut>('/search', { method: 'POST', body: input }),

  listModels: () => request<ModelOut[]>('/models'),

  listConversations: () => request<ConversationOut[]>('/conversations'),
  createConversation: (input: ConversationCreateInput) =>
    request<ConversationOut>('/conversations', { method: 'POST', body: input }),
  updateConversation: (
    id: string,
    input: {
      title?: string;
      model_id?: string;
      scope_collection_ids?: string[];
      // 005-web-agentique : interrupteur web PAR conversation (défaut false).
      web_enabled?: boolean;
    },
  ) => request<ConversationOut>(`/conversations/${id}`, { method: 'PATCH', body: input }),
  deleteConversation: (id: string) =>
    request<void>(`/conversations/${id}`, { method: 'DELETE' }),
  listMessages: (conversationId: string) =>
    request<MessageOut[]>(`/conversations/${conversationId}/messages`),

  // US4 — après un duel, l'utilisateur retient une branche (message_id) et l'autre
  // est marquée supersédée côté serveur ; la conversation reprend en mode normal.
  chooseDuel: (conversationId: string, messageId: string) =>
    request<void>(`/conversations/${conversationId}/duel/choose`, {
      method: 'POST',
      body: { message_id: messageId },
    }),

  // US2 — Fournisseurs (admin). La clé est write-only : GET ne la renvoie jamais.
  listProviders: () => request<ProviderOut[]>('/providers'),
  upsertProvider: (provider: ProviderId, input: ProviderUpsertInput) =>
    request<void>(`/providers/${provider}`, { method: 'PUT', body: input }),
  verifyProvider: (provider: ProviderId) =>
    request<ProviderVerifyOut>(`/providers/${provider}/verify`, { method: 'POST' }),
  deleteProvider: (provider: ProviderId) =>
    request<void>(`/providers/${provider}`, { method: 'DELETE' }),

  // 005-web-agentique — réglages recherche web (admin). La clé Brave est write-only.
  getWebSettings: () => request<WebSettingsOut>('/settings/web'),
  updateWebSettings: (input: WebSettingsInput) =>
    request<void>('/settings/web', { method: 'PUT', body: input }),
  // Recherche de test : valide le fournisseur configuré → {ok, results, provider}.
  testWebSettings: () =>
    request<WebSettingsTestOut>('/settings/web/test', { method: 'POST' }),

  // US4 — Viewer ancré : blob brut (via URL construite ailleurs) + transcript.
  getTranscript: (documentId: string, versionNo: number) =>
    request<TranscriptOut>(`/documents/${documentId}/versions/${versionNo}/transcript`),

  // 004-graphe — graphe de connaissances (filtré par les collections, R1).
  getGraph: (params: GraphParams = {}) => request<GraphOut>(`/graph${toQuery(params)}`),
  getEntity: (id: string) => request<EntityDetailOut>(`/graph/entities/${id}`),
  getEntityTimeline: (id: string) =>
    request<TimelineOut>(`/graph/entities/${id}/timeline`),
  // Sous-graphe centré (« Carte ») : même forme que /graph.
  getEntityMap: (id: string, depth = 2) =>
    request<GraphOut>(`/graph/entities/${id}/map${toQuery({ depth })}`),
  // Documents liés (US2) : triés serveur par force du lien.
  getRelated: (documentId: string) =>
    request<RelatedOut>(`/documents/${documentId}/related`),
  // Contradictions (US2) : 409 llm_required sans modèle → ApiError('llm_required').
  getContradictions: (documentId: string) =>
    request<ContradictionsOut>(`/documents/${documentId}/contradictions`, { method: 'POST' }),
  // Extraction rétroactive (US4, admin) : idempotente, 409 si déjà en cours.
  extractEntities: (collectionId?: string) =>
    request<ExtractOut>('/graph/extract', {
      method: 'POST',
      body: collectionId ? { collection_id: collectionId } : {},
    }),

  // 006-admin-packaging — tableau de bord, quotas, jeu de démo (admin uniquement)
  getAdminStats: () => request<AdminStatsOut>('/admin/stats'),
  getQuota: () => request<AdminQuotaOut>('/admin/quota'),
  // Quota global : null = illimité (204 en retour).
  updateQuota: (defaultMonthlyUsd: number | null) =>
    request<void>('/admin/quota', {
      method: 'PUT',
      body: { default_monthly_usd: defaultMonthlyUsd },
    }),
  // Quota d'un utilisateur : null = hérite du quota global (204 en retour).
  updateUserQuota: (userId: string, monthlyUsd: number | null) =>
    request<void>(`/admin/users/${userId}/quota`, {
      method: 'PUT',
      body: { monthly_usd: monthlyUsd },
    }),
  // Génère et ingère le corpus de démo (202, idempotent côté serveur).
  seedDemo: () => request<DemoSeedOut>('/demo/seed', { method: 'POST' }),
};

/** URL brute d'un blob de version (viewer). Sert de clé de cache et d'identifiant. */
export function blobUrl(documentId: string, versionNo: number): string {
  return `${BASE_URL}/documents/${documentId}/versions/${versionNo}/blob`;
}

/**
 * Récupère un blob de version authentifié (Bearer + cookie refresh). Nécessaire pour
 * le viewer : le blob est protégé, on ne peut pas pointer un <embed src> dessus sans
 * en-tête. Renvoie les octets bruts (pdfjs, texte, etc.). Rejette une ApiError propre.
 */
export async function fetchBlob(documentId: string, versionNo: number): Promise<Blob> {
  const path = `/documents/${documentId}/versions/${versionNo}/blob`;
  const response = await fetch(`${BASE_URL}${path}`, {
    credentials: 'include',
    headers: { ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}) },
  });
  if (response.status === 401) {
    const session = await refreshSession();
    if (session) return fetchBlob(documentId, versionNo);
  }
  if (!response.ok) throw await toApiError(response);
  return response.blob();
}
