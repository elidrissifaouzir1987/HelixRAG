import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { PanelRightIcon } from '../components/icons';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { cn } from '../lib/cn';
import { errorMessage } from '../lib/errors';
import { streamChat } from '../lib/sse';
import { strings } from '../lib/strings';
import type {
  CitationOut,
  ConversationOut,
  MessageOut,
  ModelOut,
  SseError,
} from '../lib/types';
import { ChatThread } from './chat/ChatThread';
import { Composer } from './chat/Composer';
import { ConversationSidebar } from './chat/ConversationSidebar';
import { LOCAL_PROVIDER, ModelSelector } from './chat/ModelSelector';
import { SourcesPanel } from './chat/SourcesPanel';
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
}

const EMPTY_STREAM: StreamState = {
  messageId: null,
  content: '',
  citations: [],
  citedRanks: null,
  suggestions: [],
  finalized: false,
};

export function ChatPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState('');
  const [sourcesOpen, setSourcesOpen] = useState(true);
  const [activeRank, setActiveRank] = useState<number | null>(null);

  const [stream, setStream] = useState<StreamState>(EMPTY_STREAM);
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const cardRefs = useRef(new Map<number, HTMLDivElement | null>());

  // Modèle sélectionné : suit la conversation, ou choix local pour une conversation neuve.
  const [pendingModelId, setPendingModelId] = useState<string | null>(null);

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
  const streamActiveForPanel = streaming || stream.messageId !== null || stream.citations.length > 0;

  // Citations affichées dans le panneau : le flux en cours prime, sinon la dernière réponse.
  const panelCitations = useMemo<CitationOut[]>(() => {
    if (streamActiveForPanel) return stream.citations;
    const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant');
    return lastAssistant?.citations ?? [];
  }, [streamActiveForPanel, stream.citations, messages]);

  const finalized = streamActiveForPanel
    ? stream.finalized
    : panelCitations.some((c) => c.was_cited) || !streaming;
  const noSourcesUsed =
    !streaming &&
    finalized &&
    panelCitations.length > 0 &&
    panelCitations.every((c) => !c.was_cited);

  /* --------------------------------------------------------------- */
  /* Panneau sources : ouverture + surlignage depuis une citation      */
  /* --------------------------------------------------------------- */

  const openCitation = useCallback((rank: number) => {
    setSourcesOpen(true);
    setActiveRank(rank);
    // Défilement vers la carte correspondante une fois le panneau monté.
    requestAnimationFrame(() => {
      cardRefs.current.get(rank)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });
  }, []);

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

      const errored: { value: SseError | null } = { value: null };

      await streamChat(path, {
        body,
        signal: controller.signal,
        onMessageStart: (data) =>
          setStream((s) => ({ ...s, messageId: data.message_id })),
        onCitations: (data) => {
          // Le panneau se remplit AVANT le texte : sources visibles immédiatement.
          setSourcesOpen(true);
          setStream((s) => ({ ...s, citations: data.passages }));
        },
        onDelta: (data) =>
          setStream((s) => ({ ...s, content: s.content + data.text })),
        onCitationsFinal: (data) =>
          setStream((s) => ({
            ...s,
            citedRanks: data.cited_ranks,
            finalized: true,
            citations: s.citations.map((c) => ({
              ...c,
              was_cited: data.cited_ranks.includes(c.rank),
            })),
          })),
        onSuggestions: (data) =>
          setStream((s) => ({ ...s, suggestions: data.items })),
        onError: (data) => {
          errored.value = data;
        },
      });

      abortRef.current = null;
      setStreaming(false);

      if (errored.value) {
        toast({ title: errored.value.message, variant: 'danger' });
      }

      // Rafraîchit messages + conversations (titre auto, récence) depuis le serveur,
      // qui a persisté le message final (complet/interrompu/erreur) et ses citations.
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

      // Pas de conversation active : on en crée une avec le modèle présélectionné.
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
      // Message utilisateur optimiste : affiché immédiatement dans le fil.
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

      await runStream(targetId, `/conversations/${targetId}/messages`, { content: trimmed });
    },
    [conversationId, streaming, selectedModelId, models, queryClient, navigate, runStream],
  );

  const handleRegenerate = useCallback(async () => {
    if (!conversationId || streaming) return;
    await runStream(conversationId, `/conversations/${conversationId}/regenerate`, {});
  }, [conversationId, streaming, runStream]);

  const handleStop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  /* --------------------------------------------------------------- */
  /* Conversations : création vide + sélection                        */
  /* --------------------------------------------------------------- */

  const handleNewConversation = useCallback(() => {
    if (streaming) return;
    setCreating(true);
    setPendingModelId(defaultModelId(models));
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

  // Abandon du flux si l'utilisateur quitte la page pendant le streaming.
  useEffect(() => () => abortRef.current?.abort(), []);

  // Réinitialise l'état de flux au changement de conversation.
  useEffect(() => {
    setStream(EMPTY_STREAM);
    setActiveRank(null);
  }, [conversationId]);

  const hasContent = messages.length > 0 || streaming;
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
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border px-4">
          <div className="flex min-w-0 items-center gap-3">
            <h1 className="truncate text-base font-semibold text-text-primary">
              {activeConversation?.title?.trim() || t.title}
            </h1>
          </div>
          <div className="flex items-center gap-2">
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
            streamingActive={streaming}
            activeRank={activeRank}
            suggestions={suggestions}
            onOpenCitation={openCitation}
            onRegenerate={() => void handleRegenerate()}
            onSuggestion={(text) => void sendMessage(text)}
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
        />
      </div>

      <SourcesPanel
        open={sourcesOpen}
        citations={panelCitations}
        activeRank={activeRank}
        finalized={finalized}
        noSourcesUsed={noSourcesUsed}
        onActivate={setActiveRank}
        cardRef={(rank, el) => cardRefs.current.set(rank, el)}
      />
    </div>
  );
}
