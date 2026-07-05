import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { GlobeIcon, PanelRightIcon } from '../components/icons';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { consumeChatDraft } from './graph/chatDraft';
import { cn } from '../lib/cn';
import { errorMessage } from '../lib/errors';
import { streamChat } from '../lib/sse';
import { strings } from '../lib/strings';
import type {
  CitationOut,
  ConversationOut,
  MessageOut,
  ModelOut,
  QuotaExceeded,
  SseError,
  SsePlanStep,
  SseWebSearch,
} from '../lib/types';
import { isWebCitation } from '../lib/types';
import { jobsRefetchInterval, ingestJobsQueryKey, isActiveJob } from '../lib/ingest';
import { useAuthStore } from '../stores/auth';
import { WebToggle } from './chat/WebToggle';
import { ChatThread } from './chat/ChatThread';
import { Composer } from './chat/Composer';
import { ConversationSidebar } from './chat/ConversationSidebar';
import type { DuelBranch } from './chat/DuelColumns';
import { DuelControl } from './chat/DuelControl';
import { LOCAL_PROVIDER, ModelSelector } from './chat/ModelSelector';
import { OnboardingScreen } from './chat/OnboardingScreen';
import { dismissOnboarding, isOnboardingDismissed } from './chat/onboarding';
import { ScopeControl } from './chat/ScopeControl';
import { SourcesPanel } from './chat/SourcesPanel';
import { SourceViewer } from './chat/viewer/SourceViewer';
import { WelcomeScreen } from './chat/WelcomeScreen';

const t = strings.chat;

/** Présélectionne le premier modèle local disponible, sinon le premier dispo. */
function defaultModelId(models: ModelOut[]): string | null {
  const local = models.find((m) => m.provider === LOCAL_PROVIDER && m.available);
  if (local) return local.id;
  const anyAvailable = models.find((m) => m.available);
  return anyAvailable?.id ?? models[0]?.id ?? null;
}

/** État interne d'un flux SSE en cours, découplé des données persistées. */
interface StreamState {
  messageId: string | null;
  content: string;
  citations: CitationOut[];
  citedRanks: number[] | null;
  suggestions: string[];
  finalized: boolean;
  /** Branches d'un duel, indexées par message_id (deltas entrelacés). */
  duel: DuelBranch[] | null;
  /** Étapes du plan d'une recherche approfondie (dernière par index). */
  plan: SsePlanStep[];
  /** Dernier événement de recherche web (005-web-agentique) ; null hors bascule. */
  webSearch: SseWebSearch | null;
}

const EMPTY_STREAM: StreamState = {
  messageId: null,
  content: '',
  citations: [],
  citedRanks: null,
  suggestions: [],
  finalized: false,
  duel: null,
  plan: [],
  webSearch: null,
};

export function ChatPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === 'admin';

  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState('');

  // 006 : erreur 402 quota_exceeded du dernier envoi → message dédié dans le fil.
  const [quotaError, setQuotaError] = useState<QuotaExceeded | null>(null);
  // 006 : onboarding « corpus vide » masqué (dismiss persistant localStorage).
  const [onboardingDismissed, setOnboardingDismissed] = useState(() => isOnboardingDismissed());

  // Brouillon déposé par l'écran Graphe (« Poser une question ») — consommé une fois.
  useEffect(() => {
    const pending = consumeChatDraft();
    if (pending) setDraft(pending);
  }, []);
  const [sourcesOpen, setSourcesOpen] = useState(true);
  const [activeRank, setActiveRank] = useState<number | null>(null);
  const [viewerCitation, setViewerCitation] = useState<CitationOut | null>(null);

  const [stream, setStream] = useState<StreamState>(EMPTY_STREAM);
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const cardRefs = useRef(new Map<number, HTMLDivElement | null>());

  // Modèle sélectionné : suit la conversation, ou choix local pour une conversation neuve.
  const [pendingModelId, setPendingModelId] = useState<string | null>(null);
  // Modèle du second duelliste, armé pour le PROCHAIN envoi (null = pas de duel).
  const [duelModelId, setDuelModelId] = useState<string | null>(null);
  // Mode recherche approfondie, persistant PAR conversation côté client ('' = conv neuve).
  const [deepByConversation, setDeepByConversation] = useState<Record<string, boolean>>({});
  const deepKey = conversationId ?? '';
  const deepSearch = deepByConversation[deepKey] ?? false;
  const setDeepSearch = useCallback(
    (next: boolean) => setDeepByConversation((m) => ({ ...m, [deepKey]: next })),
    [deepKey],
  );

  /* --------------------------------------------------------------- */
  /* Données                                                          */
  /* --------------------------------------------------------------- */

  const modelsQuery = useQuery({
    queryKey: ['models'],
    queryFn: () => api.listModels(),
    staleTime: 5 * 60_000,
  });
  const models = useMemo(() => modelsQuery.data ?? [], [modelsQuery.data]);

  const conversationsQuery = useQuery({
    queryKey: ['conversations'],
    queryFn: () => api.listConversations(),
  });
  const conversations = conversationsQuery.data ?? [];

  // Collections de l'utilisateur, pour le sélecteur de périmètre (scope).
  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
    staleTime: 5 * 60_000,
  });
  const collections = collectionsQuery.data ?? [];

  // 006 — corpus vide ? On lit le total des documents (limit 1 : on veut juste le compte).
  const documentsQuery = useQuery({
    queryKey: ['documents', 'onboarding-count'],
    queryFn: () => api.listDocuments({ limit: 1 }),
    staleTime: 30_000,
  });
  const documentCount = documentsQuery.data?.total ?? 0;

  // Onboarding « latché » pour la session : une fois qu'on a observé un corpus vide, on
  // garde le parcours affiché (même quand les premiers documents arrivent, pour cocher les
  // étapes ② et ③) jusqu'à ce que l'utilisateur le masque OU pose une question.
  const [onboardingLatched, setOnboardingLatched] = useState(false);
  useEffect(() => {
    if (documentsQuery.isSuccess && documentCount === 0) setOnboardingLatched(true);
  }, [documentsQuery.isSuccess, documentCount]);
  const showOnboarding = !onboardingDismissed && onboardingLatched;

  // File d'ingestion : compteur des jobs actifs pour l'étape ② (polling conditionnel).
  const ingestJobsQuery = useQuery({
    queryKey: ingestJobsQueryKey,
    queryFn: () => api.listIngestJobs(),
    enabled: showOnboarding,
    refetchInterval: (query) => jobsRefetchInterval(query.state.data),
  });
  const ingestJobsData = ingestJobsQuery.data;
  const activeJobs = (ingestJobsData ?? []).filter(isActiveJob).length;

  // Pendant l'onboarding, chaque mise à jour de la file d'ingestion peut faire apparaître
  // de nouveaux documents : on rafraîchit alors le compteur pour cocher les étapes.
  useEffect(() => {
    if (showOnboarding && ingestJobsData) {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'onboarding-count'] });
    }
  }, [showOnboarding, ingestJobsData, queryClient]);

  const seedMutation = useMutation({
    mutationFn: () => api.seedDemo(),
    onSuccess: () => {
      toast({ title: strings.onboarding.seedStarted, variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ingestJobsQueryKey });
      void queryClient.invalidateQueries({ queryKey: ['documents', 'onboarding-count'] });
    },
    onError: () => toast({ title: strings.onboarding.seedError, variant: 'danger' }),
  });

  const messagesQuery = useQuery({
    queryKey: ['messages', conversationId],
    queryFn: () => api.listMessages(conversationId as string),
    enabled: Boolean(conversationId),
  });
  const messages = useMemo<MessageOut[]>(
    () => messagesQuery.data ?? [],
    [messagesQuery.data],
  );

  const activeConversation = conversations.find((c) => c.id === conversationId) ?? null;

  // Modèle effectif : conversation active > choix en attente > défaut local.
  const selectedModelId =
    activeConversation?.model_id ?? pendingModelId ?? defaultModelId(models) ?? '';

  useEffect(() => {
    // Dès que le catalogue arrive, fixe le modèle par défaut pour une conversation neuve.
    if (!conversationId && !pendingModelId && models.length > 0) {
      setPendingModelId(defaultModelId(models));
    }
  }, [conversationId, pendingModelId, models]);

  // Suggestions du dernier message assistant persisté (rechargement de conversation).
  const persistedSuggestions = useMemo(() => {
    const last = messages[messages.length - 1];
    return last?.role === 'assistant' && last.state === 'complete' ? (last.suggestions ?? []) : [];
  }, [messages]);

  // Un flux « actif » côté panneau dès qu'il a émis quoi que ce soit (citations/id),
  // même avant d'accumuler du texte : ses citations priment sur la dernière réponse.
  const streamActiveForPanel =
    streaming || stream.messageId !== null || stream.citations.length > 0 || stream.duel !== null;

  // Citations affichées dans le panneau : le flux en cours prime, sinon la dernière réponse.
  // En duel, on agrège les citations des deux branches (dédupliquées par rang/chunk).
  const panelCitations = useMemo<CitationOut[]>(() => {
    if (streamActiveForPanel) {
      if (stream.duel) {
        const seen = new Set<string>();
        const merged: CitationOut[] = [];
        for (const branch of stream.duel) {
          for (const c of branch.citations) {
            const key = `${c.rank}:${c.chunk_id}`;
            if (!seen.has(key)) {
              seen.add(key);
              merged.push(c);
            }
          }
        }
        return merged;
      }
      return stream.citations;
    }
    const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant');
    return lastAssistant?.citations ?? [];
  }, [streamActiveForPanel, stream.citations, stream.duel, messages]);

  const finalized = streamActiveForPanel
    ? stream.finalized
    : panelCitations.some((c) => c.was_cited) || !streaming;
  const noSourcesUsed =
    !streaming &&
    finalized &&
    !stream.duel &&
    panelCitations.length > 0 &&
    panelCitations.every((c) => !c.was_cited);

  // Web activé pour la conversation (défaut false — vie privée d'abord, FR-012).
  const webEnabled = activeConversation?.web_enabled ?? false;

  // « Étendre au web » (US1) : proposé quand le web est possible pour la conversation ET
  // que la dernière réponse persistée n'a AUCUNE source interne (panneau vide, aucune
  // citation corpus, ou « aucune source utilisée »). Jamais pendant un flux ou un duel.
  const lastAssistantMessage = useMemo<MessageOut | null>(
    () => [...messages].reverse().find((m) => m.role === 'assistant') ?? null,
    [messages],
  );
  const hasInternalCitation = (lastAssistantMessage?.citations ?? []).some(
    (c) => !isWebCitation(c),
  );
  const canExtendToWeb =
    webEnabled &&
    !streaming &&
    !stream.duel &&
    lastAssistantMessage != null &&
    lastAssistantMessage.state === 'complete' &&
    !hasInternalCitation;

  /* --------------------------------------------------------------- */
  /* Panneau sources : ouverture + surlignage depuis une citation      */
  /* --------------------------------------------------------------- */

  const openCitation = useCallback(
    (rank: number) => {
      setSourcesOpen(true);
      setActiveRank(rank);
      requestAnimationFrame(() => {
        cardRefs.current.get(rank)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      });
    },
    [],
  );

  // Ouvre la visionneuse ancrée sur le passage d'un rang donné (depuis un badge [n]
  // ou le bouton « Ouvrir » d'une carte source).
  const openViewer = useCallback(
    (citation: CitationOut) => {
      setViewerCitation(citation);
    },
    [],
  );

  const openViewerByRank = useCallback(
    (rank: number) => {
      const citation = panelCitations.find((c) => c.rank === rank);
      // Citation web : pas de visionneuse — on ouvre l'URL dans un nouvel onglet
      // (rel=noopener) et on surligne la carte du panneau. Sinon, visionneuse ancrée.
      if (citation && isWebCitation(citation)) {
        if (citation.url) window.open(citation.url, '_blank', 'noopener,noreferrer');
        openCitation(rank);
        return;
      }
      if (citation) setViewerCitation(citation);
      else openCitation(rank);
    },
    [panelCitations, openCitation],
  );

  /* --------------------------------------------------------------- */
  /* Envoi d'un message (SSE)                                          */
  /* --------------------------------------------------------------- */

  const runStream = useCallback(
    async (targetConversationId: string, path: string, body: unknown) => {
      const controller = new AbortController();
      abortRef.current = controller;
      setStreaming(true);
      setStream({ ...EMPTY_STREAM });
      setActiveRank(null);
      setQuotaError(null);

      const errored: { value: SseError | null } = { value: null };

      await streamChat(path, {
        body,
        signal: controller.signal,
        onMessageStart: (data) =>
          setStream((s) => {
            // Duel : le serveur annonce les deux modèles ; on prépare deux branches
            // vides que les deltas viendront remplir selon leur message_id.
            if (data.duel_model_ids && data.duel_model_ids.length === 2) {
              return {
                ...s,
                messageId: data.message_id,
                duel: data.duel_model_ids.map((modelId) => ({
                  messageId: null,
                  modelId,
                  content: '',
                  citations: [],
                  finalized: false,
                })),
              };
            }
            return { ...s, messageId: data.message_id };
          }),
        onCitations: (data) => {
          setSourcesOpen(true);
          setStream((s) => ({ ...s, citations: data.passages }));
        },
        onDelta: (data) =>
          setStream((s) => {
            // Duel : router le fragment vers la branche du bon message_id. La première
            // branche « libre » (messageId null) adopte ce message_id.
            if (s.duel && data.message_id) {
              const duel = routeDuelDelta(s.duel, data.message_id, data.text);
              return { ...s, duel };
            }
            return { ...s, content: s.content + data.text };
          }),
        onCitationsFinal: (data) =>
          setStream((s) => {
            if (s.duel && data.message_id) {
              return {
                ...s,
                duel: s.duel.map((b) =>
                  b.messageId === data.message_id
                    ? {
                        ...b,
                        finalized: true,
                        citations: mergeCited(b.citations, s.citations, data.cited_ranks),
                      }
                    : b,
                ),
                finalized: true,
              };
            }
            return {
              ...s,
              citedRanks: data.cited_ranks,
              finalized: true,
              citations: s.citations.map((c) => ({
                ...c,
                was_cited: data.cited_ranks.includes(c.rank),
              })),
            };
          }),
        onSuggestions: (data) => setStream((s) => ({ ...s, suggestions: data.items })),
        onWebSearch: (data) => setStream((s) => ({ ...s, webSearch: data })),
        onPlanStep: (data) =>
          setStream((s) => {
            // Une étape est identifiée par son index ; la dernière émission (done/empty/
            // error) remplace le « running » initial.
            const existing = s.plan.findIndex((p) => p.index === data.index);
            const plan =
              existing >= 0
                ? s.plan.map((p) => (p.index === data.index ? data : p))
                : [...s.plan, data];
            return { ...s, plan };
          }),
        onError: (data) => {
          errored.value = data;
        },
      });

      abortRef.current = null;
      setStreaming(false);

      if (errored.value) {
        // 006 : 402 quota_exceeded → message dédié dans le fil (pas un toast générique),
        // avec plafond, consommé, échéance et suggestion de modèle local.
        if (errored.value.code === 'quota_exceeded' && errored.value.quota) {
          setQuotaError(errored.value.quota);
        } else if (errored.value.code === 'web_unavailable') {
          // 409 web_unavailable (« Étendre au web » sans fournisseur/activation) :
          // message explicatif + orientation vers les réglages / l'administrateur.
          toast({
            title: t.errors.web_unavailable,
            description: t.extendToWebUnavailable,
            variant: 'danger',
          });
        } else {
          toast({ title: errored.value.message, variant: 'danger' });
        }
      }

      await queryClient.invalidateQueries({ queryKey: ['messages', targetConversationId] });
      await queryClient.invalidateQueries({ queryKey: ['conversations'] });
    },
    [queryClient],
  );

  const sendMessage = useCallback(
    async (content: string) => {
      const trimmed = content.trim();
      if (!trimmed || streaming) return;

      let targetId = conversationId ?? null;

      if (!targetId) {
        const modelId = selectedModelId || defaultModelId(models);
        if (!modelId) {
          toast({ title: t.noModels, variant: 'danger' });
          return;
        }
        try {
          const conversation = await api.createConversation({ model_id: modelId });
          targetId = conversation.id;
          queryClient.setQueryData<ConversationOut[]>(['conversations'], (prev) =>
            prev ? [conversation, ...prev] : [conversation],
          );
          setPendingModelId(null);
          navigate(`/chat/${conversation.id}`);
        } catch (error) {
          toast({ title: errorMessage(error), variant: 'danger' });
          return;
        }
      }

      setDraft('');
      queryClient.setQueryData<MessageOut[]>(['messages', targetId], (prev) => {
        const base = prev ?? [];
        const optimistic: MessageOut = {
          id: `optimistic-${Date.now()}`,
          position: base.length,
          role: 'user',
          content: trimmed,
          model_id: null,
          usage: null,
          state: 'complete',
          duel_group: null,
          citations: [],
        };
        return [...base, optimistic];
      });

      // Recherche approfondie et duel sont exclusifs : le mode approfondi l'emporte.
      const body = deepSearch
        ? { content: trimmed, deep_search: true }
        : duelModelId
          ? { content: trimmed, duel_model_id: duelModelId }
          : { content: trimmed };
      setDuelModelId(null);
      await runStream(targetId, `/conversations/${targetId}/messages`, body);
    },
    [
      conversationId,
      streaming,
      selectedModelId,
      models,
      duelModelId,
      deepSearch,
      queryClient,
      navigate,
      runStream,
    ],
  );

  const handleRegenerate = useCallback(async () => {
    if (!conversationId || streaming) return;
    await runStream(conversationId, `/conversations/${conversationId}/regenerate`, {});
  }, [conversationId, streaming, runStream]);

  const handleStop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  /* --------------------------------------------------------------- */
  /* Duel : choix de la branche à conserver                           */
  /* --------------------------------------------------------------- */

  const handleChooseDuel = useCallback(
    async (messageId: string) => {
      if (!conversationId) return;
      try {
        await api.chooseDuel(conversationId, messageId);
        setStream(EMPTY_STREAM);
        toast({ title: t.duelChosen, variant: 'success' });
        await queryClient.invalidateQueries({ queryKey: ['messages', conversationId] });
      } catch (error) {
        toast({ title: errorMessage(error), variant: 'danger' });
      }
    },
    [conversationId, queryClient],
  );

  /* --------------------------------------------------------------- */
  /* Conversations : création vide + sélection + gestion               */
  /* --------------------------------------------------------------- */

  const handleNewConversation = useCallback(() => {
    if (streaming) return;
    setCreating(true);
    setPendingModelId(defaultModelId(models));
    setDuelModelId(null);
    setDraft('');
    navigate('/chat');
    setCreating(false);
  }, [streaming, models, navigate]);

  const handleSelectConversation = useCallback(
    (id: string) => {
      if (streaming) return;
      navigate(`/chat/${id}`);
    },
    [streaming, navigate],
  );

  const handleModelChange = useCallback(
    async (modelId: string) => {
      if (!conversationId) {
        setPendingModelId(modelId);
        return;
      }
      try {
        const updated = await api.updateConversation(conversationId, { model_id: modelId });
        queryClient.setQueryData<ConversationOut[]>(['conversations'], (prev) =>
          (prev ?? []).map((c) => (c.id === conversationId ? updated : c)),
        );
        toast({ title: t.modelChanged, variant: 'success' });
      } catch (error) {
        toast({ title: errorMessage(error), variant: 'danger' });
      }
    },
    [conversationId, queryClient],
  );

  const handleRenameConversation = useCallback(
    async (id: string, title: string) => {
      try {
        const updated = await api.updateConversation(id, { title });
        queryClient.setQueryData<ConversationOut[]>(['conversations'], (prev) =>
          (prev ?? []).map((c) => (c.id === id ? updated : c)),
        );
        toast({ title: t.renamed, variant: 'success' });
      } catch (error) {
        toast({ title: errorMessage(error), variant: 'danger' });
      }
    },
    [queryClient],
  );

  const handleDeleteConversation = useCallback(
    async (id: string) => {
      try {
        await api.deleteConversation(id);
        queryClient.setQueryData<ConversationOut[]>(['conversations'], (prev) =>
          (prev ?? []).filter((c) => c.id !== id),
        );
        toast({ title: t.conversationDeleted, variant: 'success' });
        if (id === conversationId) navigate('/chat');
      } catch (error) {
        toast({ title: errorMessage(error), variant: 'danger' });
      }
    },
    [conversationId, queryClient, navigate],
  );

  const handleScopeChange = useCallback(
    async (ids: string[]) => {
      if (!conversationId) return;
      try {
        const updated = await api.updateConversation(conversationId, { scope_collection_ids: ids });
        queryClient.setQueryData<ConversationOut[]>(['conversations'], (prev) =>
          (prev ?? []).map((c) => (c.id === conversationId ? updated : c)),
        );
        toast({ title: t.scopeUpdated, variant: 'success' });
      } catch (error) {
        toast({ title: errorMessage(error), variant: 'danger' });
      }
    },
    [conversationId, queryClient],
  );

  // Interrupteur « Recherche web » (005-web-agentique) → PATCH web_enabled.
  const handleWebToggle = useCallback(
    async (next: boolean) => {
      if (!conversationId) return;
      try {
        const updated = await api.updateConversation(conversationId, { web_enabled: next });
        queryClient.setQueryData<ConversationOut[]>(['conversations'], (prev) =>
          (prev ?? []).map((c) => (c.id === conversationId ? updated : c)),
        );
        toast({
          title: next ? t.webEnabledToast : t.webDisabledToast,
          variant: 'success',
        });
      } catch (error) {
        toast({ title: errorMessage(error), variant: 'danger' });
      }
    },
    [conversationId, queryClient],
  );

  // « Étendre au web » : rejoue le dernier message utilisateur avec force_web (US1).
  const handleExtendToWeb = useCallback(async () => {
    if (!conversationId || streaming) return;
    const lastUser = [...messages].reverse().find((m) => m.role === 'user');
    if (!lastUser) return;
    await runStream(conversationId, `/conversations/${conversationId}/messages`, {
      content: lastUser.content,
      force_web: true,
    });
  }, [conversationId, streaming, messages, runStream]);

  // Abandon du flux si l'utilisateur quitte la page pendant le streaming.
  useEffect(() => () => abortRef.current?.abort(), []);

  // Réinitialise l'état de flux au changement de conversation.
  useEffect(() => {
    setStream(EMPTY_STREAM);
    setActiveRank(null);
    setDuelModelId(null);
    setViewerCitation(null);
    setQuotaError(null);
  }, [conversationId]);

  const handleAskDemo = useCallback(() => {
    setDraft(strings.onboarding.demoQuestion);
  }, []);

  const handleDismissOnboarding = useCallback(() => {
    dismissOnboarding();
    setOnboardingDismissed(true);
  }, []);

  const hasContent = messages.length > 0 || streaming || stream.duel !== null || quotaError !== null;
  const suggestions = stream.suggestions.length > 0 ? stream.suggestions : persistedSuggestions;

  /* --------------------------------------------------------------- */
  /* Rendu                                                            */
  /* --------------------------------------------------------------- */

  return (
    <div className="flex min-w-0 flex-1">
      <ConversationSidebar
        conversations={conversations}
        activeId={conversationId ?? null}
        loading={conversationsQuery.isPending}
        error={conversationsQuery.isError}
        creating={creating}
        onSelect={handleSelectConversation}
        onNew={handleNewConversation}
        onRetry={() => void conversationsQuery.refetch()}
        onRename={(id, title) => void handleRenameConversation(id, title)}
        onDelete={(id) => void handleDeleteConversation(id)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border px-4">
          <div className="flex min-w-0 items-center gap-3">
            <h1 className="truncate text-base font-semibold text-text-primary">
              {activeConversation?.title?.trim() || t.title}
            </h1>
            {activeConversation && webEnabled && (
              <span
                className="inline-flex shrink-0 items-center gap-1 rounded-full bg-web-soft px-2 py-0.5 text-xs font-medium text-web"
                title={t.webToggleTooltip}
              >
                <GlobeIcon size={11} />
                {t.webEnabledBadge}
              </span>
            )}
            {activeConversation && (
              <ScopeControl
                collections={collections}
                scopeIds={activeConversation.scope_collection_ids}
                disabled={streaming}
                onApply={(ids) => void handleScopeChange(ids)}
              />
            )}
            {activeConversation && (
              <WebToggle
                enabled={webEnabled}
                disabled={streaming}
                onToggle={(next) => void handleWebToggle(next)}
              />
            )}
          </div>
          <div className="flex items-center gap-2">
            <DuelControl
              models={models}
              currentModelId={selectedModelId}
              duelModelId={duelModelId}
              disabled={streaming || deepSearch}
              onStart={setDuelModelId}
              onCancel={() => setDuelModelId(null)}
            />
            <ModelSelector
              models={models}
              selectedId={selectedModelId}
              onSelect={(id) => void handleModelChange(id)}
              disabled={streaming}
            />
            <button
              type="button"
              aria-label={t.sourcesToggle}
              aria-pressed={sourcesOpen}
              onClick={() => setSourcesOpen((open) => !open)}
              className={cn(
                'inline-flex size-8 items-center justify-center rounded-sm border border-border transition-colors duration-150',
                sourcesOpen
                  ? 'bg-accent-soft text-accent'
                  : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
              )}
            >
              <PanelRightIcon size={16} />
            </button>
          </div>
        </header>

        {hasContent ? (
          <ChatThread
            messages={messages}
            models={models}
            streaming={streaming}
            streamingContent={stream.content || null}
            streamingActive={streaming && stream.duel === null}
            duelBranches={stream.duel}
            planSteps={stream.plan}
            webSearch={stream.webSearch}
            quotaError={quotaError}
            canExtendToWeb={canExtendToWeb}
            activeRank={activeRank}
            suggestions={suggestions}
            onOpenCitation={openViewerByRank}
            onRegenerate={() => void handleRegenerate()}
            onExtendToWeb={() => void handleExtendToWeb()}
            onSuggestion={(text) => void sendMessage(text)}
            onChooseDuel={(messageId) => void handleChooseDuel(messageId)}
          />
        ) : showOnboarding ? (
          <OnboardingScreen
            isAdmin={isAdmin}
            documentCount={documentCount}
            activeJobs={activeJobs}
            seeding={seedMutation.isPending}
            onSeedDemo={() => seedMutation.mutate()}
            onAskDemo={handleAskDemo}
            onDismiss={handleDismissOnboarding}
          />
        ) : (
          <WelcomeScreen onExample={(question) => void sendMessage(question)} />
        )}

        <Composer
          value={draft}
          onChange={setDraft}
          onSend={() => void sendMessage(draft)}
          onStop={handleStop}
          streaming={streaming}
          deepSearch={deepSearch}
          onToggleDeepSearch={(next) => {
            setDeepSearch(next);
            if (next) setDuelModelId(null); // exclusif du duel
          }}
        />
      </div>

      <SourcesPanel
        open={sourcesOpen}
        citations={panelCitations}
        activeRank={activeRank}
        finalized={finalized}
        noSourcesUsed={noSourcesUsed}
        onActivate={setActiveRank}
        onOpen={openViewer}
        cardRef={(rank, el) => cardRefs.current.set(rank, el)}
      />

      {viewerCitation && (
        <SourceViewer citation={viewerCitation} onClose={() => setViewerCitation(null)} />
      )}
    </div>
  );
}

/* ----------------------------------------------------------------- */
/* Helpers duel (pure)                                                */
/* ----------------------------------------------------------------- */

/** Route un fragment vers la branche du bon message_id ; adopte la 1re branche libre. */
function routeDuelDelta(branches: DuelBranch[], messageId: string, text: string): DuelBranch[] {
  let claimed = false;
  const next = branches.map((b) => {
    if (b.messageId === messageId) {
      claimed = true;
      return { ...b, content: b.content + text };
    }
    return b;
  });
  if (claimed) return next;
  // Première branche non encore associée à un message_id → elle l'adopte.
  const freeIndex = next.findIndex((b) => b.messageId === null);
  if (freeIndex >= 0) {
    next[freeIndex] = { ...next[freeIndex], messageId, content: next[freeIndex].content + text };
  }
  return next;
}

/** Sous-ensemble des citations réellement citées par une branche (was_cited=true). */
function mergeCited(
  existing: CitationOut[],
  provided: CitationOut[],
  citedRanks: number[],
): CitationOut[] {
  const source = existing.length > 0 ? existing : provided;
  return source
    .filter((c) => citedRanks.includes(c.rank))
    .map((c) => ({ ...c, was_cited: true }));
}
