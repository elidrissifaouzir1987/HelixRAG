import type {
  AdminStatsOut,
  ChunkOut,
  CitationOut,
  CollectionOut,
  ConnectorOut,
  ContradictionsOut,
  ConversationOut,
  DocumentDetailOut,
  DocumentOut,
  EntityDetailOut,
  GraphOut,
  IngestJobOut,
  MessageOut,
  ModelOut,
  ProviderOut,
  RelatedOut,
  SourceOut,
  SourceRunOut,
  TimelineOut,
  TranscriptOut,
  UserOut,
  WebSettingsOut,
} from '../lib/types';

export const adminUser: UserOut = {
  id: 'u-admin',
  email: 'admin@omniscia.test',
  display_name: 'Admin Test',
  role: 'admin',
  is_active: true,
  created_at: '2026-01-01T09:00:00Z',
};

export const memberUser: UserOut = {
  id: 'u-member',
  email: 'membre@omniscia.test',
  display_name: 'Membre Test',
  role: 'member',
  is_active: true,
  created_at: '2026-01-02T09:00:00Z',
};

export const collectionA: CollectionOut = {
  id: 'c-1',
  name: 'Projets internes',
  description: 'Documentation des projets en cours',
  member_count: 3,
  created_at: '2026-02-01T10:00:00Z',
};

export const collectionB: CollectionOut = {
  id: 'c-2',
  name: 'Veille technologique',
  description: null,
  member_count: 1,
  created_at: '2026-03-15T10:00:00Z',
};

/* ------------------------------------------------------------------ */
/* 002-ingestion                                                       */
/* ------------------------------------------------------------------ */

export const documentPdf: DocumentOut = {
  id: 'd-1',
  title: 'Rapport annuel 2025',
  doc_type: 'pdf',
  status: 'active',
  collection: { id: 'c-1', name: 'Projets internes' },
  locations_count: 2,
  current_version_no: 2,
  created_at: '2026-04-01T10:00:00Z',
  updated_at: '2026-04-10T10:00:00Z',
};

export const documentAudio: DocumentOut = {
  id: 'd-2',
  title: 'Réunion produit — mars',
  doc_type: 'audio',
  status: 'removed',
  collection: { id: 'c-1', name: 'Projets internes' },
  locations_count: 1,
  current_version_no: 1,
  created_at: '2026-03-20T10:00:00Z',
  updated_at: '2026-03-20T10:00:00Z',
};

export const documentDetail: DocumentDetailOut = {
  ...documentPdf,
  meta: { author: 'Équipe finance', lang: 'fr' },
  locations: [
    {
      source_name: 'Upload manuel',
      connector_slug: 'upload',
      path: 'rapport-annuel-2025.pdf',
      last_seen_at: '2026-04-01T10:00:00Z',
    },
    {
      source_name: 'Drive équipe',
      connector_slug: 'gdrive',
      path: '/Finance/rapport-annuel-2025.pdf',
      last_seen_at: '2026-04-10T10:00:00Z',
    },
  ],
  versions: [
    { version_no: 2, created_at: '2026-04-10T10:00:00Z', is_current: true, content_hash: 'abcdef123456ffff' },
    { version_no: 1, created_at: '2026-04-01T10:00:00Z', is_current: false, content_hash: '0011223344556677' },
  ],
};

export const chunkTable: ChunkOut = {
  id: 'ch-1',
  position: 0,
  kind: 'table',
  text: 'Chiffre d’affaires par trimestre — T1 120, T2 135, T3 150, T4 180.',
  section_path: ['Résultats', 'Chiffre d’affaires'],
  page: 4,
  t0: null,
  t1: null,
  lang: 'fr',
  summary: 'Croissance trimestrielle régulière du chiffre d’affaires.',
  entities: [{ name: 'Direction financière', kind: 'org' }],
  is_duplicate: false,
};

export const chunkAudio: ChunkOut = {
  id: 'ch-2',
  position: 1,
  kind: 'av',
  text: 'Bonjour à tous, commençons par le point sur la feuille de route produit.',
  section_path: [],
  page: null,
  t0: 75,
  t1: 128,
  lang: 'fr',
  summary: null,
  entities: [],
  is_duplicate: false,
};

export const jobRunning: IngestJobOut = {
  id: 'j-1',
  filename: 'rapport-annuel-2025.pdf',
  status: 'running',
  stage: 'extract',
  progress: 0.4,
  error: null,
  document_id: null,
  source_id: 's-upload',
  collection_id: 'c-1',
  created_at: '2026-04-01T10:00:00Z',
  updated_at: '2026-04-01T10:01:00Z',
};

export const jobFailed: IngestJobOut = {
  id: 'j-2',
  filename: 'archive-corrompue.docx',
  status: 'failed',
  stage: null,
  progress: 0,
  error: 'Le fichier semble corrompu et ne peut être lu.',
  document_id: null,
  source_id: 's-upload',
  collection_id: 'c-1',
  created_at: '2026-04-01T10:00:00Z',
  updated_at: '2026-04-01T10:02:00Z',
};

export const jobDone: IngestJobOut = {
  id: 'j-3',
  filename: 'notes-reunion.md',
  status: 'done',
  stage: 'index',
  progress: 1,
  error: null,
  document_id: 'd-3',
  source_id: 's-upload',
  collection_id: 'c-1',
  created_at: '2026-04-01T09:00:00Z',
  updated_at: '2026-04-01T09:05:00Z',
};

export const runSuccess: SourceRunOut = {
  id: 'r-1',
  started_at: '2026-04-10T08:00:00Z',
  finished_at: '2026-04-10T08:02:00Z',
  status: 'success',
  stats: { discovered: 5, ingested: 3, removed: 0, failed: 0 },
  error: null,
};

export const runError: SourceRunOut = {
  id: 'r-0',
  started_at: '2026-04-09T08:00:00Z',
  finished_at: '2026-04-09T08:00:30Z',
  status: 'error',
  stats: { discovered: 0, ingested: 0 },
  error: 'Accès refusé au chemin surveillé.',
};

export const sourceFolder: SourceOut = {
  id: 's-1',
  connector_slug: 'folder',
  name: 'Dossier partagé',
  collection: { id: 'c-1', name: 'Projets internes' },
  config: { path: '/data/partage' },
  schedule: null,
  status: 'active',
  cursor_summary: '42 fichiers suivis',
  last_run: runSuccess,
  created_at: '2026-04-01T10:00:00Z',
};

export const sourceSyncing: SourceOut = {
  ...sourceFolder,
  id: 's-2',
  name: 'Dépôt applicatif',
  connector_slug: 'git',
  config: { repo_url: 'https://example.test/app.git' },
  last_run: {
    id: 'r-run',
    started_at: '2026-04-11T09:00:00Z',
    finished_at: null,
    status: 'running',
    stats: {},
    error: null,
  },
};

/** Source Google Drive non encore autorisée : config.authorize_url présent. */
export const sourceGdriveUnauthorized: SourceOut = {
  id: 's-3',
  connector_slug: 'gdrive',
  name: 'Drive équipe',
  collection: { id: 'c-1', name: 'Projets internes' },
  config: { authorize_url: 'https://accounts.google.test/o/oauth2/auth?client_id=demo' },
  schedule: null,
  status: 'paused',
  cursor_summary: null,
  last_run: null,
  created_at: '2026-04-11T10:00:00Z',
};

/* ------------------------------------------------------------------ */
/* 003-retrieval-chat                                                  */
/* ------------------------------------------------------------------ */

export const modelLocal: ModelOut = {
  id: 'ollama/llama3.1',
  provider: 'local',
  label: 'Llama 3.1 (local)',
  quality: 'medium',
  speed: 'high',
  price_in: 0,
  price_out: 0,
  available: true,
};

export const modelCloud: ModelOut = {
  id: 'anthropic/claude',
  provider: 'anthropic',
  label: 'Claude',
  quality: 'high',
  speed: 'medium',
  price_in: 3,
  price_out: 15,
  available: true,
};

export const modelUnavailable: ModelOut = {
  id: 'openai/gpt',
  provider: 'openai',
  label: 'GPT (clé absente)',
  quality: 'high',
  speed: 'medium',
  price_in: 2.5,
  price_out: 10,
  available: false,
};

export const models: ModelOut[] = [modelLocal, modelCloud, modelUnavailable];

export const conversationA: ConversationOut = {
  id: 'conv-1',
  title: 'Résultats financiers',
  model_id: 'ollama/llama3.1',
  scope_collection_ids: [],
  updated_at: '2026-07-05T10:00:00Z',
  message_count: 2,
};

export const conversationB: ConversationOut = {
  id: 'conv-2',
  title: null,
  model_id: 'ollama/llama3.1',
  scope_collection_ids: ['c-1'],
  updated_at: '2026-07-04T10:00:00Z',
  message_count: 0,
};

export const citationCited: CitationOut = {
  rank: 1,
  chunk_id: 'ch-1',
  document_id: 'd-1',
  document_title: 'Rapport annuel 2025',
  doc_type: 'pdf',
  snippet: 'Le chiffre d’affaires a progressé de 18 % sur l’exercice.',
  section_path: ['Résultats', 'Chiffre d’affaires'],
  page: 7,
  t0: null,
  t1: null,
  version_no: 2,
  was_cited: true,
};

export const citationUncited: CitationOut = {
  rank: 2,
  chunk_id: 'ch-9',
  document_id: 'd-2',
  document_title: 'Notes de réunion',
  doc_type: 'text',
  snippet: 'Passage fourni au modèle mais non retenu dans la réponse.',
  section_path: ['Divers'],
  page: null,
  t0: null,
  t1: null,
  version_no: 1,
  was_cited: false,
};

/** Citation web (005-web-agentique) : origin web, url/site/web_title, chunk_id null. */
export const citationWeb: CitationOut = {
  rank: 3,
  chunk_id: null,
  document_id: 'web-1',
  document_title: 'Nouveautés IA 2026 — Exemple',
  doc_type: 'text',
  snippet: 'Les modèles agentiques dominent les déploiements d’entreprise en 2026.',
  section_path: [],
  page: null,
  t0: null,
  t1: null,
  version_no: 0,
  was_cited: true,
  origin: 'web',
  url: 'https://blog.example.com/ia-2026',
  web_title: 'Nouveautés IA 2026 — Exemple',
  site: 'blog.example.com',
};

/** Conversation avec la recherche web activée (interrupteur ON). */
export const conversationWeb: ConversationOut = {
  ...conversationA,
  web_enabled: true,
};

export const messageUser: MessageOut = {
  id: 'm-1',
  position: 0,
  role: 'user',
  content: 'Quels sont les résultats financiers ?',
  model_id: null,
  usage: null,
  state: 'complete',
  duel_group: null,
  citations: [],
};

export const messageAssistant: MessageOut = {
  id: 'm-2',
  position: 1,
  role: 'assistant',
  content: 'Le chiffre d’affaires a progressé de 18 % [1].',
  model_id: 'ollama/llama3.1',
  usage: { input_tokens: 1200, output_tokens: 80, cost_usd: 0 },
  state: 'complete',
  duel_group: null,
  citations: [citationCited, citationUncited],
  suggestions: ['Détaille la marge nette', 'Compare avec 2024'],
};

/** Fournisseurs (US2) : un configuré+valide, un non configuré, un compat avec base_url. */
export const providers: ProviderOut[] = [
  { provider: 'anthropic', status: 'valid', verified_at: '2026-07-01T10:00:00Z' },
  { provider: 'openai', status: 'unset', verified_at: null },
  { provider: 'google', status: 'unverified', verified_at: null },
  {
    provider: 'openai_compat',
    status: 'invalid',
    verified_at: '2026-07-02T10:00:00Z',
    base_url: 'https://endpoint.example/v1',
  },
];

/** Réglages recherche web (005-web-agentique) : SearXNG configuré, seuil par défaut. */
export const webSettings: WebSettingsOut = {
  provider: 'searxng',
  searxng_url: 'https://searxng.example',
  has_brave_key: false,
  confidence_threshold: 0.15,
  max_results: 5,
};

/** Réglages web désactivés (fournisseur « none »). */
export const webSettingsNone: WebSettingsOut = {
  provider: 'none',
  searxng_url: null,
  has_brave_key: false,
  confidence_threshold: 0.15,
  max_results: 5,
};

/** Transcript audio/vidéo (US4 viewer). */
export const transcript: TranscriptOut = {
  segments: [
    { t0: 0, t1: 30, text: 'Introduction et ordre du jour.', chunk_id: 'ch-0' },
    { t0: 75, t1: 128, text: 'Point sur la feuille de route produit.', chunk_id: 'ch-2' },
    { t0: 130, t1: 180, text: 'Questions diverses.', chunk_id: 'ch-3' },
  ],
};

/** Citation pointant un passage audio (pour tester le TranscriptViewer). */
export const citationAudio: CitationOut = {
  rank: 1,
  chunk_id: 'ch-2',
  document_id: 'd-2',
  document_title: 'Réunion produit — mars',
  doc_type: 'audio',
  snippet: 'Point sur la feuille de route produit.',
  section_path: [],
  page: null,
  t0: 75,
  t1: 128,
  version_no: 1,
  was_cited: true,
};

export const connectors: ConnectorOut[] = [
  {
    slug: 'folder',
    title: 'Dossier surveillé',
    description: 'Un dossier local dont les fichiers sont ingérés automatiquement.',
    config_schema: {
      type: 'object',
      required: ['path'],
      properties: {
        path: {
          type: 'string',
          title: 'Chemin du dossier',
          description: 'Chemin absolu du dossier à surveiller.',
        },
        recursive: {
          type: 'boolean',
          title: 'Inclure les sous-dossiers',
          default: true,
        },
      },
    },
  },
  {
    slug: 'git',
    title: 'Dépôt Git',
    description: 'Un dépôt Git cloné puis synchronisé par commit.',
    config_schema: {
      type: 'object',
      required: ['repo_url'],
      properties: {
        repo_url: {
          type: 'string',
          title: 'URL du dépôt',
          description: 'URL de clonage HTTPS ou SSH.',
        },
        branches: {
          type: 'array',
          title: 'Branches suivies',
          items: { type: 'string' },
        },
        token: {
          type: 'string',
          title: 'Jeton d’accès',
          format: 'password',
        },
      },
    },
  },
  {
    slug: 'gdrive',
    title: 'Google Drive',
    description: 'Un espace Google Drive synchronisé en delta.',
    config_schema: {
      type: 'object',
      required: ['client_id', 'client_secret'],
      properties: {
        client_id: { type: 'string', title: 'Identifiant client OAuth' },
        client_secret: { type: 'string', title: 'Secret client OAuth', format: 'password' },
      },
    },
  },
];

/* ------------------------------------------------------------------ */
/* 004-graphe                                                          */
/* ------------------------------------------------------------------ */

/** Graphe démo : deux entités (une personne très connectée, un projet) + un document. */
export const graphData: GraphOut = {
  nodes: [
    { id: 'e-alice', kind: 'entity', label: 'Alice Martin', entity_kind: 'person', degree: 5 },
    { id: 'e-omniscia', kind: 'entity', label: 'Omniscia', entity_kind: 'project', degree: 3 },
    { id: 'd-1', kind: 'document', label: 'Rapport annuel 2025', doc_type: 'pdf', degree: 2 },
  ],
  edges: [
    { src: 'd-1', dst: 'e-alice', relation: 'mentionne', weight: 2 },
    { src: 'e-alice', dst: 'e-omniscia', relation: 'co_occurre', weight: 1 },
  ],
  truncated: false,
  total_nodes: 3,
};

/** Graphe tronqué (plafond d'affichage atteint) pour tester le bandeau. */
export const graphTruncated: GraphOut = {
  ...graphData,
  truncated: true,
  total_nodes: 900,
};

/** Graphe vide (corpus jamais enrichi) pour l'état vide + CTA extraction. */
export const graphEmpty: GraphOut = {
  nodes: [],
  edges: [],
  truncated: false,
  total_nodes: 0,
};

/** Détail d'une entité : alias, degré, mentions ancrées, documents liés. */
export const entityDetail: EntityDetailOut = {
  entity: {
    id: 'e-alice',
    name: 'Alice Martin',
    kind: 'person',
    aliases: ['A. Martin', 'Alice M.'],
    degree: 5,
  },
  mentions: [
    {
      chunk_id: 'ch-1',
      document_id: 'd-1',
      document_title: 'Rapport annuel 2025',
      snippet: 'Alice Martin a présenté les résultats du quatrième trimestre.',
      section_path: ['Résultats', 'Synthèse'],
      page: 7,
      t0: null,
    },
  ],
  documents: [
    { id: 'd-1', title: 'Rapport annuel 2025', doc_type: 'pdf', mention_count: 3 },
  ],
};

/** Chronologie d'une entité, deux entrées datées groupées par document. */
export const entityTimeline: TimelineOut = {
  items: [
    {
      date: '2025-01-15T00:00:00Z',
      date_source: 'source',
      document: { id: 'd-1', title: 'Rapport annuel 2025', doc_type: 'pdf' },
      passages: [
        {
          chunk_id: 'ch-1',
          snippet: 'Lancement du projet Omniscia en janvier.',
          section_path: ['Introduction'],
          page: 2,
          t0: null,
        },
      ],
    },
    {
      date: '2025-06-20T00:00:00Z',
      date_source: 'ingestion',
      document: { id: 'd-2', title: 'Réunion produit — juin', doc_type: 'audio' },
      passages: [
        { chunk_id: 'ch-2', snippet: 'Point d’étape sur Omniscia.', t0: 75 },
      ],
    },
  ],
};

/** Documents liés à un document (triés par force). */
export const relatedDocuments: RelatedOut = {
  items: [
    {
      document: { id: 'd-2', title: 'Notes de réunion', doc_type: 'text' },
      strength: 8,
      reasons: [
        { type: 'shared_entities', detail: 'Alice Martin, Omniscia' },
        { type: 'co_mention', detail: '3 co-mentions' },
      ],
    },
  ],
};

/* ------------------------------------------------------------------ */
/* 006-admin-packaging — tableau de bord admin                         */
/* ------------------------------------------------------------------ */

/** Stats admin complètes : volumes, coûts (par modèle/fournisseur), qualité, santé, users. */
export const adminStats: AdminStatsOut = {
  volumes: {
    documents: 128,
    chunks: 3540,
    entities: 412,
    conversations: 57,
    users: 6,
  },
  costs: {
    month_usd: 12.4,
    total_usd: 87.9,
    by_provider: [
      { provider: 'anthropic', month_usd: 9.1 },
      { provider: 'openai', month_usd: 3.3 },
    ],
    by_model: [
      { model_id: 'anthropic/claude', month_usd: 9.1, messages: 210 },
      { model_id: 'openai/gpt', month_usd: 3.3, messages: 88 },
      { model_id: 'ollama/llama3.1', month_usd: 0, messages: 540 },
    ],
  },
  quality: {
    no_source_rate_30d: 0.12,
    top_documents: [
      { id: 'd-1', title: 'Rapport annuel 2025', citations: 42 },
      { id: 'd-2', title: 'Notes de réunion', citations: 17 },
    ],
    recent_questions: [
      {
        content: 'Quels sont les résultats du dernier trimestre ?',
        created_at: '2026-07-05T09:30:00Z',
        model_id: 'anthropic/claude',
      },
      {
        content: 'Résume la feuille de route produit.',
        created_at: '2026-07-04T14:10:00Z',
        model_id: 'ollama/llama3.1',
      },
    ],
  },
  health: {
    api: true,
    ml: true,
    ollama: false,
    pending_jobs: 2,
    sources_in_error: 1,
  },
  users: [
    { id: 'u-admin', email: 'admin@omniscia.test', month_cost_usd: 7.5, quota_usd: null },
    { id: 'u-member', email: 'membre@omniscia.test', month_cost_usd: 4.9, quota_usd: 20 },
  ],
};

/** Stats admin « corpus vide / rien consommé » pour les états vides. */
export const adminStatsEmpty: AdminStatsOut = {
  volumes: { documents: 0, chunks: 0, entities: 0, conversations: 0, users: 1 },
  costs: { month_usd: 0, total_usd: 0, by_provider: [], by_model: [] },
  quality: { no_source_rate_30d: 0, top_documents: [], recent_questions: [] },
  health: { api: true, ml: false, ollama: false, pending_jobs: 0, sources_in_error: 0 },
  users: [{ id: 'u-admin', email: 'admin@omniscia.test', month_cost_usd: 0, quota_usd: null }],
};

/** Contradictions détectées : une paire de passages opposés. */
export const contradictions: ContradictionsOut = {
  pairs: [
    {
      a: {
        chunk_id: 'ch-a',
        document_id: 'd-1',
        document_title: 'Rapport annuel 2025',
        snippet: 'Le lancement a eu lieu en janvier 2025.',
        section_path: ['Chronologie'],
        page: 3,
      },
      b: {
        chunk_id: 'ch-b',
        document_id: 'd-2',
        document_title: 'Notes de réunion',
        snippet: 'Le lancement était prévu pour mars 2025.',
        section_path: ['Planning'],
      },
      justification: 'Les deux passages datent le lancement à des mois différents.',
    },
  ],
  judged_candidates: 4,
  model_id: 'ollama/llama3.1',
};
