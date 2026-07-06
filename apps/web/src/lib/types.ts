/**
 * Types du contrat REST v1 (specs/001-socle/contracts/api.md
 * + specs/002-ingestion/contracts/api.md).
 */

export type Role = 'admin' | 'member' | 'viewer';

export interface UserOut {
  id: string;
  email: string;
  display_name: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface CollectionOut {
  id: string;
  name: string;
  description: string | null;
  member_count: number;
  created_at: string;
}

export interface MemberOut {
  user: UserOut;
  collection_role: string | null;
}

export interface SessionOut {
  access_token: string;
  user: UserOut;
}

/* ------------------------------------------------------------------ */
/* 002-ingestion                                                       */
/* ------------------------------------------------------------------ */

/** Référence légère à une collection (imbriquée dans documents/sources). */
export interface CollectionRef {
  id: string;
  name: string;
}

export type DocType = 'pdf' | 'office' | 'text' | 'image' | 'audio' | 'video' | 'code';

export type DocumentStatus = 'active' | 'removed';

export type IngestJobStatus = 'pending' | 'running' | 'done' | 'failed';

export type ChunkKind = 'text' | 'table' | 'code' | 'image' | 'av';

export type SourceStatus = 'active' | 'paused' | 'error';

export type SourceRunStatus = 'running' | 'success' | 'error';

/** Enveloppe paginée `{items, total}` des listes 002. */
export interface Paginated<T> {
  items: T[];
  total: number;
}

export interface DocumentOut {
  id: string;
  title: string;
  doc_type: DocType;
  status: DocumentStatus;
  collection: CollectionRef;
  locations_count: number;
  current_version_no: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentLocationOut {
  source_name: string;
  connector_slug: string;
  path: string;
  last_seen_at: string;
}

export interface DocumentVersionOut {
  version_no: number;
  created_at: string;
  is_current: boolean;
  content_hash: string;
}

export interface DocumentDetailOut extends DocumentOut {
  meta: Record<string, unknown>;
  locations: DocumentLocationOut[];
  versions: DocumentVersionOut[];
}

export interface EntityRef {
  name: string;
  kind: string;
}

export interface ChunkOut {
  id: string;
  position: number;
  kind: ChunkKind;
  text: string;
  section_path: string[];
  page: number | null;
  t0: number | null;
  t1: number | null;
  lang: string | null;
  summary: string | null;
  entities: EntityRef[];
  is_duplicate: boolean;
}

export interface IngestJobOut {
  id: string;
  filename: string;
  status: IngestJobStatus;
  stage: string | null;
  /** Progression 0–1. */
  progress: number;
  error: string | null;
  document_id: string | null;
  source_id: string;
  collection_id: string;
  created_at: string;
  updated_at: string;
}

export interface SourceRunOut {
  id: string;
  started_at: string;
  finished_at: string | null;
  status: SourceRunStatus;
  stats: Record<string, number>;
  error: string | null;
}

export interface SourceOut {
  id: string;
  connector_slug: string;
  name: string;
  collection: CollectionRef;
  config: Record<string, unknown>;
  schedule: string | null;
  status: SourceStatus;
  cursor_summary: string | null;
  last_run: SourceRunOut | null;
  created_at: string;
}

/* ------------------------------------------------------------------ */
/* Connecteurs — schéma JSON → formulaire auto (GET /connectors)       */
/* ------------------------------------------------------------------ */

/** Sous-ensemble de JSON Schema exploité pour générer le formulaire d'une source. */
export interface ConnectorPropertySchema {
  type?: 'string' | 'boolean' | 'array' | 'number' | 'integer' | string;
  title?: string;
  description?: string;
  /** Pour `type: 'array'` d'éléments simples (chaînes). */
  items?: { type?: string };
  default?: unknown;
  /** Champ à masquer (mot de passe, secret) → Input type password. */
  format?: string;
  enum?: string[];
}

export interface ConnectorConfigSchema {
  type?: 'object' | string;
  properties?: Record<string, ConnectorPropertySchema>;
  required?: string[];
}

export interface ConnectorOut {
  slug: string;
  title: string;
  description: string;
  config_schema: ConnectorConfigSchema;
}

/** Corps de POST /sources. */
export interface SourceCreateInput {
  connector_slug: string;
  name: string;
  collection_id: string;
  config: Record<string, unknown>;
  schedule?: string;
}

/** Corps de PATCH /sources/{id}. */
export interface SourceUpdateInput {
  name?: string;
  config?: Record<string, unknown>;
  schedule?: string | null;
  status?: SourceStatus;
}

/* ------------------------------------------------------------------ */
/* 003-retrieval-chat                                                  */
/* ------------------------------------------------------------------ */

export type MessageRole = 'user' | 'assistant';

/** État d'un message assistant (contrat SSE). */
export type MessageState = 'streaming' | 'complete' | 'interrupted' | 'error';

/** Étiquettes indicatives d'un modèle (catalogue). */
export type ModelTier = 'low' | 'medium' | 'high';

/** Modèle du catalogue (GET /models). */
export interface ModelOut {
  id: string;
  provider: string;
  label: string;
  quality: ModelTier;
  speed: ModelTier;
  price_in: number;
  price_out: number;
  available: boolean;
}

/** Compte d'usage d'un message (émis en fin de flux). */
export interface UsageOut {
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
}

/**
 * Origine d'une citation (005-web-agentique, FR-003) : `internal` = passage ancré du
 * corpus (ancrage habituel) ; `web` = résultat de recherche web éphémère (URL/titre/site).
 * Absent des réponses antérieures à 005 → traité comme `internal` par défaut.
 */
export type CitationOrigin = 'internal' | 'web';

/**
 * Citation résolue côté serveur (FR-014) : lien message ↔ passage.
 * `was_cited` distingue les passages réellement cités des passages fournis.
 *
 * 005-web-agentique : une citation web porte `origin: "web"`, `url`, `web_title`, `site`
 * et un `chunk_id` null (pas de passage interne associé). Les champs internes
 * (`section_path`, `page`, `t0`/`t1`, `version_no`) restent présents mais vides/neutres.
 */
export interface CitationOut {
  rank: number;
  /** null pour une citation web (aucun passage interne). */
  chunk_id: string | null;
  document_id: string;
  document_title: string;
  doc_type: DocType;
  snippet: string;
  section_path: string[];
  page: number | null;
  t0: number | null;
  t1: number | null;
  version_no: number;
  was_cited: boolean;
  /** Origine (défaut `internal` si absent, rétrocompat 001-004). */
  origin?: CitationOrigin;
  /** Citation web : URL de la page (lien nouvel onglet). */
  url?: string | null;
  /** Citation web : titre de la page. */
  web_title?: string | null;
  /** Citation web : nom de domaine / site source. */
  site?: string | null;
}

/** true si la citation provient du web (origin explicitement `web`). */
export function isWebCitation(citation: CitationOut): boolean {
  return citation.origin === 'web';
}

export interface MessageOut {
  id: string;
  position: number;
  role: MessageRole;
  content: string;
  model_id: string | null;
  usage: UsageOut | null;
  state: MessageState;
  duel_group: string | null;
  citations: CitationOut[];
  /** Suggestions de suivi (présentes sur le dernier message assistant complet). */
  suggestions?: string[];
}

export interface ConversationOut {
  id: string;
  title: string | null;
  model_id: string;
  scope_collection_ids: string[];
  updated_at: string;
  message_count: number;
  /**
   * 005-web-agentique : recherche web autorisée pour cette conversation (défaut false —
   * vie privée d'abord, FR-012). Absent des réponses antérieures → traité comme false.
   */
  web_enabled?: boolean;
}

/** Corps de POST /conversations. */
export interface ConversationCreateInput {
  model_id: string;
  scope_collection_ids?: string[];
}

/** Passage brut renvoyé par POST /search (panneau recherche). */
export interface PassageOut {
  chunk_id: string;
  document: { id: string; title: string; doc_type: DocType };
  text: string;
  snippet: string;
  score: number;
  section_path: string[];
  page: number | null;
  t0: number | null;
  t1: number | null;
  version_no: number;
}

export interface SearchResultOut {
  passages: PassageOut[];
  timings_ms: number;
}

/* ------------------------------------------------------------------ */
/* 003 US2 — Fournisseurs (admin)                                      */
/* ------------------------------------------------------------------ */

/**
 * Fournisseurs supportés (FR-006). `openai_compat` = endpoint OpenAI-compatible
 * générique (champ base_url requis), couvre aussi un Ollama exposé en /v1.
 */
export type ProviderId = 'anthropic' | 'openai' | 'google' | 'openai_compat';

/**
 * État de vérification d'une clé fournisseur. `unset` = aucune clé enregistrée ;
 * `unverified` = clé enregistrée mais jamais testée ; `valid`/`invalid` = dernier
 * résultat de « Tester la connexion ». La clé n'est JAMAIS renvoyée (write-only).
 */
export type ProviderStatus = 'unset' | 'unverified' | 'valid' | 'invalid';

/** État d'un fournisseur (GET /providers, admin). */
export interface ProviderOut {
  provider: ProviderId;
  status: ProviderStatus;
  verified_at: string | null;
  base_url?: string | null;
}

/** Corps de PUT /providers/{provider} (write-only). */
export interface ProviderUpsertInput {
  api_key: string;
  base_url?: string;
}

/** Réponse de POST /providers/{provider}/verify. */
export interface ProviderVerifyOut {
  status: ProviderStatus;
}

/* ------------------------------------------------------------------ */
/* 005-web-agentique — réglages recherche web (admin)                  */
/* ------------------------------------------------------------------ */

/** Fournisseur de recherche web (FR-001). `none` = fonction désactivée. */
export type WebProvider = 'none' | 'searxng' | 'brave';

/**
 * État des réglages web (GET /settings/web, admin). La clé Brave est write-only
 * (`has_brave_key` indique seulement sa présence, jamais sa valeur).
 */
export interface WebSettingsOut {
  provider: WebProvider;
  searxng_url?: string | null;
  has_brave_key: boolean;
  /** Seuil de bascule (score de rerank sous lequel le web se déclenche). */
  confidence_threshold: number;
  max_results: number;
}

/** Corps de PUT /settings/web (write-only pour brave_api_key). */
export interface WebSettingsInput {
  provider: WebProvider;
  searxng_url?: string | null;
  /** Fourni uniquement pour (re)définir la clé Brave ; jamais relu. */
  brave_api_key?: string;
  confidence_threshold: number;
  max_results: number;
}

/** Réponse de POST /settings/web/test (recherche de test). */
export interface WebSettingsTestOut {
  ok: boolean;
  results: number;
  provider: WebProvider;
}

/* ------------------------------------------------------------------ */
/* 003 US4 — Viewer ancré                                              */
/* ------------------------------------------------------------------ */

/** Un segment de transcript audio/vidéo (GET .../transcript). */
export interface TranscriptSegment {
  t0: number;
  t1: number;
  text: string;
  chunk_id: string;
}

/** Réponse de GET /documents/{id}/versions/{no}/transcript. */
export interface TranscriptOut {
  segments: TranscriptSegment[];
}

/* ------------------------------------------------------------------ */
/* Événements SSE du flux chat (contracts/sse.md)                      */
/* ------------------------------------------------------------------ */

export interface SseMessageStart {
  message_id: string;
  model_id: string;
  duel_model_ids?: string[];
}
export interface SseCitations {
  passages: CitationOut[];
}
export interface SseDelta {
  text: string;
  message_id?: string;
}
export interface SseCitationsFinal {
  cited_ranks: number[];
  message_id?: string;
}
export interface SseUsage extends UsageOut {
  message_id?: string;
}
export interface SseSuggestions {
  items: string[];
}
/** Outils du plan de recherche approfondie (004, FR-009). */
export type DeepTool = 'search' | 'timeline' | 'entity_map' | 'related' | 'finish';
export type PlanStepStatus = 'running' | 'done' | 'empty' | 'error';
/**
 * Une étape du plan de recherche approfondie (événement `plan_step`, émis AVANT le
 * flux standard, deux fois par étape : running puis done|empty|error).
 */
export interface SsePlanStep {
  index: number;
  label: string;
  tool: DeepTool;
  status: PlanStepStatus;
  found?: number;
}
/**
 * État d'une bascule vers la recherche web (005-web-agentique). `searching` = requêtes
 * émises (affiche « recherche web… ») ; `done` = fusion prête (N résultats) ;
 * `unavailable` = fournisseur en panne/quota/absent → réponse corpus seul, note discrète.
 */
export type WebSearchStatus = 'searching' | 'done' | 'unavailable';

/**
 * Événement `web_search` : émis AVANT `citations` quand la bascule web joue (seuil ou
 * force_web). Les `queries` sont les requêtes émises, `results` le nombre de résultats
 * une fois `done`.
 */
export interface SseWebSearch {
  status: WebSearchStatus;
  queries: string[];
  results?: number;
}

export interface SseDone {
  message_id: string;
  state: 'complete';
}
export interface SseError {
  code: string;
  message: string;
  message_id?: string;
  /**
   * 006-admin-packaging : présent quand `code === 'quota_exceeded'` (402 avant flux).
   * Porte le plafond, la consommation du mois et la date de réinitialisation.
   */
  quota?: QuotaExceeded;
}

/** Callbacks typés d'un flux de réponse chat. */
export interface ChatStreamHandlers {
  onMessageStart?: (data: SseMessageStart) => void;
  onCitations?: (data: SseCitations) => void;
  onDelta?: (data: SseDelta) => void;
  onCitationsFinal?: (data: SseCitationsFinal) => void;
  onUsage?: (data: SseUsage) => void;
  onSuggestions?: (data: SseSuggestions) => void;
  /** Progression d'une recherche approfondie (mode deep). */
  onPlanStep?: (data: SsePlanStep) => void;
  /** Bascule vers la recherche web (005-web-agentique) : searching → done|unavailable. */
  onWebSearch?: (data: SseWebSearch) => void;
  onDone?: (data: SseDone) => void;
  onError?: (data: SseError) => void;
}

/* ------------------------------------------------------------------ */
/* 004-graphe — graphe de connaissances + corrélations                */
/* ------------------------------------------------------------------ */

/**
 * Types d'entité connus (résolution v1 = nom normalisé + type, cf. 002/004).
 * `autre` sert de repli, notamment pour l'extraction heuristique locale.
 */
export type EntityKind =
  | 'person'
  | 'org'
  | 'project'
  | 'tech'
  | 'event'
  | 'other';

/** Relations typées des arêtes du graphe (FR-001). */
export type GraphRelation =
  | 'mentionne'
  | 'co_occurre'
  | 'ecrit_par'
  | 'versionne'
  | 'contredit';

/** Un nœud du graphe : entité (typée) ou document (forme distincte). */
export interface GraphNode {
  id: string;
  kind: 'entity' | 'document';
  label: string;
  /** Présent si `kind === 'entity'`. */
  entity_kind?: EntityKind;
  /** Présent si `kind === 'document'`. */
  doc_type?: DocType;
  /** Nombre de liens : pilote la taille du nœud. */
  degree: number;
  /** Communauté Louvain du sous-graphe autorisé (couleur « Communautés »). */
  community?: number | null;
}

/** Une arête du graphe (source → destination), typée et pondérée. */
export interface GraphEdge {
  src: string;
  dst: string;
  relation: GraphRelation;
  weight: number;
}

/**
 * Réponse de GET /graph (et /graph/entities/{id}/map). `truncated` signale que le
 * plafond d'affichage est atteint : seuls les nœuds les plus connectés sont renvoyés.
 */
export interface GraphOut {
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
  total_nodes: number;
}

/** Un passage ancré qui mentionne une entité (panneau nœud). */
export interface EntityMention {
  chunk_id: string;
  document_id: string;
  document_title: string;
  snippet: string;
  section_path: string[];
  page: number | null;
  t0: number | null;
}

/** Un document lié à une entité (compteur de mentions). */
export interface EntityDocumentRef {
  id: string;
  title: string;
  doc_type: DocType;
  mention_count: number;
}

/** Réponse de GET /graph/entities/{id}. */
export interface EntityDetailOut {
  entity: {
    id: string;
    name: string;
    kind: EntityKind;
    aliases: string[];
    degree: number;
  };
  mentions: EntityMention[];
  documents: EntityDocumentRef[];
}

/** Référence légère à un document (chronologie, contradictions). */
export interface TimelineDocumentRef {
  id: string;
  title: string;
  doc_type: DocType;
}

/** Un passage cliquable d'une entrée de chronologie. */
export interface TimelinePassage {
  chunk_id: string;
  snippet: string;
  section_path?: string[];
  page?: number | null;
  t0?: number | null;
}

/** Une entrée datée de chronologie, groupée par document. */
export interface TimelineItem {
  date: string;
  /** `source` = date issue des métadonnées ; `ingestion` = repli. */
  date_source: 'source' | 'ingestion';
  document: TimelineDocumentRef;
  passages: TimelinePassage[];
}

/** Réponse de GET /graph/entities/{id}/timeline (ordonnée). */
export interface TimelineOut {
  items: TimelineItem[];
}

/** Raison d'un lien entre deux documents (avec détail lisible). */
export interface RelatedReason {
  type: 'shared_entities' | 'version' | 'co_mention';
  detail: string;
}

/** Un document lié, avec force du lien et justifications. */
export interface RelatedDocument {
  document: DocumentDetailRef;
  strength: number;
  reasons: RelatedReason[];
}

/** Référence document renvoyée par /documents/{id}/related. */
export interface DocumentDetailRef {
  id: string;
  title: string;
  doc_type: DocType;
}

/** Réponse de GET /documents/{id}/related (triée par force). */
export interface RelatedOut {
  items: RelatedDocument[];
}

/** Référence à un passage (paire de contradictions). */
export interface PassageRef {
  chunk_id: string;
  document_id: string;
  document_title: string;
  snippet: string;
  section_path?: string[];
  page?: number | null;
  t0?: number | null;
}

/** Une paire de passages jugés contradictoires, avec justification. */
export interface ContradictionPair {
  a: PassageRef;
  b: PassageRef;
  justification: string;
}

/**
 * Réponse de POST /documents/{id}/contradictions. `202` (job en cours) est renvoyé
 * sans corps utile ; `409 llm_required` sans modèle configuré (traité via ApiError).
 */
export interface ContradictionsOut {
  pairs: ContradictionPair[];
  judged_candidates: number;
  model_id: string;
}

/** Réponse de POST /graph/extract (admin) : travaux mis en file. */
export interface ExtractOut {
  jobs: IngestJobOut[];
}

/* ------------------------------------------------------------------ */
/* 006-admin-packaging — tableau de bord admin, quotas, jeu de démo    */
/* ------------------------------------------------------------------ */

/** Volumes du corpus (GET /admin/stats). */
export interface AdminVolumes {
  documents: number;
  chunks: number;
  entities: number;
  conversations: number;
  users: number;
}

/** Coût mensuel d'un fournisseur (répartition). */
export interface AdminCostByProvider {
  provider: string;
  month_usd: number;
}

/** Coût mensuel d'un modèle (micro-barre + nombre de messages). */
export interface AdminCostByModel {
  model_id: string;
  month_usd: number;
  messages: number;
}

/** Coûts du mois courant + total cumulé, ventilés par fournisseur et par modèle. */
export interface AdminCosts {
  month_usd: number;
  total_usd: number;
  by_provider: AdminCostByProvider[];
  by_model: AdminCostByModel[];
}

/** Un document parmi les plus cités (qualité). */
export interface AdminTopDocument {
  id: string;
  title: string;
  citations: number;
}

/** Une des dernières questions posées (qualité). */
export interface AdminRecentQuestion {
  content: string;
  created_at: string;
  model_id: string | null;
}

/** Signaux de qualité : taux « aucune source » 30 j, top documents, questions récentes. */
export interface AdminQuality {
  no_source_rate_30d: number;
  top_documents: AdminTopDocument[];
  recent_questions: AdminRecentQuestion[];
}

/** Santé de la plateforme : services, jobs en attente, sources en erreur. */
export interface AdminHealth {
  api: boolean;
  ml: boolean;
  ollama: boolean;
  pending_jobs: number;
  sources_in_error: number;
}

/** Consommation et quota d'un utilisateur (édition inline). */
export interface AdminUserUsage {
  id: string;
  email: string;
  month_cost_usd: number;
  /** Quota mensuel propre ; null = hérite du quota global. */
  quota_usd: number | null;
}

/** Réponse de GET /admin/stats (admin uniquement). */
export interface AdminStatsOut {
  volumes: AdminVolumes;
  costs: AdminCosts;
  quality: AdminQuality;
  health: AdminHealth;
  users: AdminUserUsage[];
}

/** Réponse de GET /admin/quota : quota mensuel global (null = illimité). */
export interface AdminQuotaOut {
  default_monthly_usd: number | null;
}

/** Réponse de POST /demo/seed : jobs d'ingestion mis en file. */
export interface DemoSeedOut {
  jobs: IngestJobOut[];
}

/**
 * Détail d'une erreur 402 `quota_exceeded` (garde de quota chat). Le modèle demandé a
 * un prix > 0 et la consommation du mois a atteint le quota effectif de l'utilisateur.
 */
export interface QuotaExceeded {
  limit_usd: number;
  spent_usd: number;
  resets_at: string;
}
