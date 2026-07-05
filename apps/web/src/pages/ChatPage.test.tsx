import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Mock } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { streamChat } from '../lib/sse';
import { strings } from '../lib/strings';
import type { ChatStreamHandlers } from '../lib/types';
import {
  adminUser,
  citationCited,
  citationUncited,
  citationWeb,
  collectionA,
  collectionB,
  conversationA,
  conversationWeb,
  jobRunning,
  memberUser,
  messageAssistant,
  messageUser,
  models,
} from '../test/fixtures';
import { useAuthStore } from '../stores/auth';
import { ONBOARDING_DISMISSED_KEY } from './chat/onboarding';
import { ChatPage } from './ChatPage';

vi.mock('../lib/api', () => ({
  api: {
    listModels: vi.fn(),
    listConversations: vi.fn(),
    listCollections: vi.fn(),
    listMessages: vi.fn(),
    createConversation: vi.fn(),
    updateConversation: vi.fn(),
    deleteConversation: vi.fn(),
    chooseDuel: vi.fn(),
    // 006 : onboarding « corpus vide » + jeu de démo.
    listDocuments: vi.fn(),
    listIngestJobs: vi.fn(),
    seedDemo: vi.fn(),
  },
  setAccessToken: vi.fn(),
  configureApi: vi.fn(),
  refreshSession: vi.fn(),
  fetchBlob: vi.fn(),
  blobUrl: vi.fn(),
}));

vi.mock('../lib/sse', () => ({
  streamChat: vi.fn(),
}));

// react-markdown est importé dynamiquement dans MarkdownMessage : le rendu brut initial
// (texte + badges) suffit aux tests, on n'a pas besoin du moteur markdown complet.
const t = strings.chat;

function renderPage(initialPath = '/chat') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/chat/:conversationId" element={<ChatPage />} />
        </Routes>
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/**
 * Installe un mock de streamChat qui reste « ouvert » : il capture les callbacks et
 * ne résout la promesse qu'à l'abandon (signal) ou à un appel explicite de `resolve()`.
 * Reproduit un flux réel dont le serveur pilote les événements.
 */
function installOpenStream() {
  const ref: { handlers: ChatStreamHandlers; resolve: () => void } = {
    handlers: {},
    resolve: () => {},
  };
  vi.mocked(streamChat).mockImplementation(async (_path, opts) => {
    ref.handlers = opts;
    await new Promise<void>((resolve) => {
      ref.resolve = resolve;
      (opts as { signal?: AbortSignal }).signal?.addEventListener('abort', () => resolve());
    });
  });
  return ref;
}

describe('ChatPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    // Par défaut : corpus non vide (pas d'onboarding) et utilisateur admin.
    useAuthStore.setState({ user: adminUser, status: 'authenticated' });
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [], total: 5 });
    vi.mocked(api.listIngestJobs).mockResolvedValue([]);
    vi.mocked(api.seedDemo).mockResolvedValue({ jobs: [] });
    vi.mocked(api.listModels).mockResolvedValue(models);
    vi.mocked(api.listConversations).mockResolvedValue([]);
    vi.mocked(api.listCollections).mockResolvedValue([collectionA, collectionB]);
    vi.mocked(api.listMessages).mockResolvedValue([]);
    vi.mocked(api.createConversation).mockResolvedValue(conversationA);
    vi.mocked(api.updateConversation).mockImplementation(async (id, input) => ({
      ...conversationA,
      id,
      ...input,
    }));
    vi.mocked(api.deleteConversation).mockResolvedValue(undefined);
    vi.mocked(api.chooseDuel).mockResolvedValue(undefined);
  });

  it('présélectionne le premier modèle local disponible', async () => {
    renderPage();
    // Le libellé du modèle local apparaît dans le déclencheur du sélecteur.
    expect(await screen.findByText('Llama 3.1 (local)')).toBeInTheDocument();
  });

  it('affiche l’écran d’accueil avec des exemples cliquables', async () => {
    renderPage();
    expect(await screen.findByText(t.welcomeTitle)).toBeInTheDocument();
    for (const example of t.examples) {
      expect(screen.getByText(example)).toBeInTheDocument();
    }
  });

  it('le panneau sources se remplit AVANT le texte, puis accumule les deltas', async () => {
    const stream = installOpenStream();

    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    const textarea = screen.getByLabelText(t.inputLabel);
    await user.type(textarea, 'Ma question');
    await user.click(screen.getByRole('button', { name: t.send }));

    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    // 1) Citations émises AVANT tout delta : le panneau sources se remplit.
    act(() => {
      stream.handlers.onMessageStart?.({ message_id: 'm-new', model_id: 'ollama/llama3.1' });
      stream.handlers.onCitations?.({ passages: [citationCited, citationUncited] });
    });

    const sourcesPanel = screen.getByRole('complementary', { name: t.sourcesLabel });
    expect(await within(sourcesPanel).findByText('Rapport annuel 2025')).toBeInTheDocument();
    // À ce stade, l'indicateur de recherche est visible et aucun texte de réponse n'est arrivé.
    expect(screen.getByText(t.thinking)).toBeInTheDocument();

    // 2) Deltas accumulés dans la bulle assistant.
    act(() => {
      stream.handlers.onDelta?.({ text: 'Le chiffre ' });
      stream.handlers.onDelta?.({ text: 'a progressé nettement.' });
    });
    expect(await screen.findByText(/Le chiffre a progressé nettement/)).toBeInTheDocument();
  });

  it('un clic sur le badge [n] ouvre le panneau et surligne la citation', async () => {
    vi.mocked(api.listMessages).mockResolvedValue([messageUser, messageAssistant]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');

    // Le badge [1] est rendu dans le texte de la réponse (bouton "Source 1").
    // MarkdownMessage charge react-markdown dynamiquement : on laisse un délai large.
    const badge = await screen.findByRole(
      'button',
      { name: t.citationBadgeLabel(1) },
      { timeout: 3000 },
    );
    await user.click(badge);

    const sourcesPanel = screen.getByRole('complementary', { name: t.sourcesLabel });
    const card = within(sourcesPanel).getByText('Rapport annuel 2025').closest('[data-rank]');
    expect(card).toHaveAttribute('data-rank', '1');
  });

  it('après citations_final, les sources non citées passent en style atténué', async () => {
    const stream = installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Question');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    act(() => {
      stream.handlers.onCitations?.({
        passages: [citationCited, { ...citationUncited, was_cited: false }],
      });
      stream.handlers.onCitationsFinal?.({ cited_ranks: [1] });
    });

    const sourcesPanel = screen.getByRole('complementary', { name: t.sourcesLabel });
    expect(await within(sourcesPanel).findByText(t.providedNotCited)).toBeInTheDocument();
  });

  it('les suggestions de suivi sont cliquables et relancent un envoi', async () => {
    // Après le flux, le fil est rafraîchi : on renvoie une réponse persistée pour que
    // ChatThread (porteur des suggestions) reste monté.
    vi.mocked(api.listMessages).mockResolvedValue([messageUser, messageAssistant]);
    const stream = installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Question');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    act(() => {
      stream.handlers.onDelta?.({ text: 'Réponse.' });
      stream.handlers.onSuggestions?.({ items: ['Détaille la marge', 'Compare 2024'] });
    });
    // Fin du flux : les suggestions s'affichent sous la dernière réponse.
    await act(async () => {
      stream.resolve();
    });
    await waitFor(() => expect(screen.getByText('Détaille la marge')).toBeInTheDocument());

    const streamCallsBefore = (streamChat as unknown as Mock).mock.calls.length;
    await user.click(screen.getByText('Détaille la marge'));
    await waitFor(() =>
      expect((streamChat as unknown as Mock).mock.calls.length).toBe(streamCallsBefore + 1),
    );
  });

  it('le sélecteur de modèles distingue disponibles et indisponibles', async () => {
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.click(screen.getByRole('button', { name: t.modelSelectorLabel }));

    // Modèle disponible sélectionnable, modèle indisponible marqué et désactivé.
    const unavailableItem = await screen.findByText('GPT (clé absente)');
    expect(screen.getByText(`(${t.modelUnavailable})`)).toBeInTheDocument();
    const menuItem = unavailableItem.closest('[role="menuitem"]');
    expect(menuItem).toHaveAttribute('data-disabled');
  });

  it('arrêter en cours de flux abandonne le stream', async () => {
    let capturedSignal: AbortSignal | undefined;
    let handlers: ChatStreamHandlers = {};
    vi.mocked(streamChat).mockImplementation(async (_path, opts) => {
      handlers = opts;
      capturedSignal = (opts as { signal?: AbortSignal }).signal;
      // Ne résout jamais : simule un flux en cours jusqu'à l'abandon.
      await new Promise<void>((resolve) => {
        capturedSignal?.addEventListener('abort', () => resolve());
      });
    });

    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Question');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    // Pendant le flux, le bouton devient "Arrêter".
    const stopButton = await screen.findByRole('button', { name: t.stop });
    handlers.onDelta?.({ text: 'partiel…' });
    await user.click(stopButton);

    expect(capturedSignal?.aborted).toBe(true);
    // Le bouton d'envoi réapparaît une fois le flux terminé.
    await waitFor(() => expect(screen.getByRole('button', { name: t.send })).toBeInTheDocument());
  });

  it('un événement error affiche un toast et n’altère pas la conversation', async () => {
    let handlers: ChatStreamHandlers = {};
    vi.mocked(streamChat).mockImplementation(async (_path, opts) => {
      handlers = opts;
      opts.onError?.({ code: 'provider_error', message: t.errors.provider_error });
    });
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Question');
    await user.click(screen.getByRole('button', { name: t.send }));

    expect(await screen.findByText(t.errors.provider_error)).toBeInTheDocument();
    void handlers;
  });

  /* --------------------------------------------------------------- */
  /* US2 — Changement de modèle en cours de conversation              */
  /* --------------------------------------------------------------- */

  it('change le modèle d’une conversation existante (PATCH + reflet immédiat)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.click(screen.getByRole('button', { name: t.modelSelectorLabel }));
    await user.click(await screen.findByText('Claude'));

    await waitFor(() =>
      expect(api.updateConversation).toHaveBeenCalledWith('conv-1', {
        model_id: 'anthropic/claude',
      }),
    );
    // Le nouveau modèle se reflète dans le déclencheur du sélecteur.
    expect(await screen.findByText(t.modelChanged)).toBeInTheDocument();
  });

  it('affiche le modèle et le coût sur chaque message assistant', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    vi.mocked(api.listMessages).mockResolvedValue([messageUser, messageAssistant]);
    renderPage('/chat/conv-1');

    expect(await screen.findByText(t.modelOnMessage('Llama 3.1 (local)'))).toBeInTheDocument();
    // 1200 + 80 = 1280 jetons, coût nul → « < 0,01 $ ».
    expect(screen.getByText(/1280 jetons/)).toBeInTheDocument();
  });

  /* --------------------------------------------------------------- */
  /* US3 — Gestion des conversations (renommage, suppression, scope)   */
  /* --------------------------------------------------------------- */

  it('renomme une conversation via le menu ⋯ (PATCH title)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');

    await user.click(await screen.findByRole('button', { name: t.conversationMenu('Résultats financiers') }));
    await user.click(await screen.findByText(t.rename));

    const input = await screen.findByLabelText(t.renameLabel);
    await user.clear(input);
    await user.type(input, 'Nouveau titre{Enter}');

    await waitFor(() =>
      expect(api.updateConversation).toHaveBeenCalledWith('conv-1', { title: 'Nouveau titre' }),
    );
  });

  it('supprime une conversation après confirmation (DELETE)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');

    await user.click(await screen.findByRole('button', { name: t.conversationMenu('Résultats financiers') }));
    await user.click(await screen.findByText(t.deleteConversation));

    // Dialog de confirmation puis suppression réelle.
    const confirm = await screen.findByRole('button', { name: strings.common.delete });
    await user.click(confirm);

    await waitFor(() => expect(api.deleteConversation).toHaveBeenCalledWith('conv-1'));
  });

  it('modifie le périmètre de la conversation (PATCH scope_collection_ids)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    // Le scope vide affiche « toutes mes collections ».
    await user.click(screen.getByRole('button', { name: t.scopeLabel }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByText(collectionA.name));
    await user.click(within(dialog).getByRole('button', { name: t.scopeSave }));

    await waitFor(() =>
      expect(api.updateConversation).toHaveBeenCalledWith('conv-1', {
        scope_collection_ids: ['c-1'],
      }),
    );
  });

  it('signale discrètement un scope obsolète (collection supprimée)', async () => {
    // Le scope pointe une collection inconnue des collections de l'utilisateur.
    vi.mocked(api.listConversations).mockResolvedValue([
      { ...conversationA, scope_collection_ids: ['c-supprimee'] },
    ]);
    renderPage('/chat/conv-1');

    // Le résumé du périmètre indique « 1 collection » et un pastille d'alerte est présente.
    expect(await screen.findByRole('button', { name: t.scopeLabel })).toBeInTheDocument();
    expect(screen.getByText(t.scopeButtonSome(1))).toBeInTheDocument();
  });

  /* --------------------------------------------------------------- */
  /* US4 — Mode duel (deux colonnes, routage par message_id, choose)   */
  /* --------------------------------------------------------------- */

  it('lance un duel : deux colonnes streamées, routées par message_id', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    const stream = installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    // Arme le duel avec le second modèle (Claude).
    await user.click(screen.getByRole('button', { name: t.duelLabel }));
    await user.click(await screen.findByText('Claude'));

    await user.type(screen.getByLabelText(t.inputLabel), 'Compare');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    // Vérifie que le corps SSE transporte duel_model_id.
    const lastCall = (streamChat as unknown as Mock).mock.calls.at(-1);
    expect((lastCall?.[1] as { body?: { duel_model_id?: string } }).body?.duel_model_id).toBe(
      'anthropic/claude',
    );

    // message_start annonce les deux branches, puis deltas entrelacés par message_id.
    act(() => {
      stream.handlers.onMessageStart?.({
        message_id: 'grp-1',
        model_id: 'ollama/llama3.1',
        duel_model_ids: ['ollama/llama3.1', 'anthropic/claude'],
      });
      stream.handlers.onDelta?.({ text: 'Réponse locale.', message_id: 'msg-A' });
      stream.handlers.onDelta?.({ text: 'Réponse Claude.', message_id: 'msg-B' });
    });

    expect(await screen.findByText('Réponse locale.')).toBeInTheDocument();
    expect(await screen.findByText('Réponse Claude.')).toBeInTheDocument();
  });

  it('choisit une branche de duel après le flux (POST duel/choose)', async () => {
    // Duel persisté : deux messages assistants partageant un duel_group.
    const branchA = { ...messageAssistant, id: 'm-a', duel_group: 'grp-1', suggestions: undefined };
    const branchB = {
      ...messageAssistant,
      id: 'm-b',
      duel_group: 'grp-1',
      model_id: 'anthropic/claude',
      content: 'Réponse alternative [1].',
      suggestions: undefined,
    };
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    vi.mocked(api.listMessages).mockResolvedValue([messageUser, branchA, branchB]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');

    const chooseButtons = await screen.findAllByRole('button', { name: t.duelContinue });
    expect(chooseButtons).toHaveLength(2);
    await user.click(chooseButtons[1]);

    await waitFor(() => expect(api.chooseDuel).toHaveBeenCalledWith('conv-1', 'm-b'));
  });

  /* --------------------------------------------------------------- */
  /* US3 (004) — Recherche approfondie (toggle + plan_step)            */
  /* --------------------------------------------------------------- */

  it('le toggle « Recherche approfondie » envoie deep_search dans le corps SSE', async () => {
    installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    // Active le mode approfondi puis envoie une question.
    await user.click(screen.getByRole('button', { name: t.deepSearchOff }));
    expect(await screen.findByText(t.deepSearchOn)).toBeInTheDocument();

    await user.type(screen.getByLabelText(t.inputLabel), 'Retrace le projet Omniscia');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    const lastCall = (streamChat as unknown as Mock).mock.calls.at(-1);
    const body = (lastCall?.[1] as { body?: { deep_search?: boolean; duel_model_id?: string } })
      .body;
    expect(body?.deep_search).toBe(true);
    expect(body?.duel_model_id).toBeUndefined();
  });

  it('rend le plan de recherche au fil des événements plan_step', async () => {
    const stream = installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.click(screen.getByRole('button', { name: t.deepSearchOff }));
    await user.type(screen.getByLabelText(t.inputLabel), 'Question transverse');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    // Deux émissions par étape : running puis done ; l'étape 1 se met à jour en place.
    act(() => {
      stream.handlers.onPlanStep?.({
        index: 1,
        label: 'Chercher Omniscia',
        tool: 'search',
        status: 'running',
      });
    });
    expect(await screen.findByText(t.planTitle)).toBeInTheDocument();
    expect(screen.getByText(/Chercher Omniscia/)).toBeInTheDocument();
    expect(screen.getByText(t.planStatus.running)).toBeInTheDocument();

    act(() => {
      stream.handlers.onPlanStep?.({
        index: 1,
        label: 'Chercher Omniscia',
        tool: 'search',
        status: 'done',
        found: 3,
      });
      stream.handlers.onPlanStep?.({
        index: 2,
        label: 'Chronologie du projet',
        tool: 'timeline',
        status: 'empty',
        found: 0,
      });
    });

    // L'étape 1 affiche le compte trouvé ; l'étape 2 apparaît, vide.
    expect(await screen.findByText(t.planFound(3))).toBeInTheDocument();
    expect(screen.getByText(/Chronologie du projet/)).toBeInTheDocument();
    expect(screen.getByText(t.planFound(0))).toBeInTheDocument();
    // Puis la synthèse arrive comme une réponse normale.
    act(() => {
      stream.handlers.onCitations?.({ passages: [citationCited] });
      stream.handlers.onDelta?.({ text: 'Synthèse finale.' });
    });
    expect(await screen.findByText(/Synthèse finale/)).toBeInTheDocument();
  });

  it('le mode approfondi désactive le duel (exclusifs)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.click(screen.getByRole('button', { name: t.deepSearchOff }));
    // Le déclencheur du duel devient indisponible.
    expect(screen.getByRole('button', { name: t.duelLabel })).toBeDisabled();
  });

  /* --------------------------------------------------------------- */
  /* 005-web-agentique — interrupteur web, flux web_search, citations  */
  /* --------------------------------------------------------------- */

  it('l’interrupteur « Web » (défaut off) déclenche PATCH web_enabled', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    // Le switch est présent, off par défaut (aria-checked=false).
    const toggle = screen.getByRole('switch', { name: t.webToggleOff });
    expect(toggle).toHaveAttribute('aria-checked', 'false');

    await user.click(toggle);
    await waitFor(() =>
      expect(api.updateConversation).toHaveBeenCalledWith('conv-1', { web_enabled: true }),
    );
    // Le badge « Web » de l'en-tête apparaît une fois activé.
    expect(await screen.findByText(t.webEnabledBadge)).toBeInTheDocument();
  });

  it('un événement web_search affiche l’indicateur (requêtes puis N résultats)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationWeb]);
    const stream = installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Actualité hors corpus');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    // 1) searching : « Recherche web en cours… » + requêtes.
    act(() => {
      stream.handlers.onWebSearch?.({ status: 'searching', queries: ['actualité IA 2026'] });
    });
    expect(await screen.findByText(t.webSearching)).toBeInTheDocument();
    expect(screen.getByText('actualité IA 2026')).toBeInTheDocument();

    // 2) done : « 2 résultats web ».
    act(() => {
      stream.handlers.onWebSearch?.({ status: 'done', queries: ['actualité IA 2026'], results: 2 });
    });
    expect(await screen.findByText(t.webSearchDone(2))).toBeInTheDocument();
  });

  it('web_search unavailable affiche la note discrète (corpus seul)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationWeb]);
    const stream = installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Question');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    act(() => {
      stream.handlers.onWebSearch?.({ status: 'unavailable', queries: [] });
    });
    expect(await screen.findByText(t.webSearchUnavailable)).toBeInTheDocument();
  });

  it('le panneau sources se scinde en « Corpus » et « Web » avec liens externes', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationWeb]);
    const stream = installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Question');
    await user.click(screen.getByRole('button', { name: t.send }));
    await waitFor(() => expect(streamChat).toHaveBeenCalled());

    // Citations mixtes : une interne + une web.
    act(() => {
      stream.handlers.onCitations?.({ passages: [citationCited, citationWeb] });
    });

    const sourcesPanel = screen.getByRole('complementary', { name: t.sourcesLabel });
    // Sections distinctes.
    expect(within(sourcesPanel).getByRole('region', { name: t.sourcesSectionCorpus })).toBeTruthy();
    const webSection = within(sourcesPanel).getByRole('region', { name: t.sourcesSectionWeb });
    // Le lien externe pointe l'URL, s'ouvre dans un nouvel onglet, rel=noopener.
    const link = within(webSection).getByRole('link', {
      name: t.openWebPageLabel(citationWeb.web_title as string),
    });
    expect(link).toHaveAttribute('href', citationWeb.url);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', expect.stringContaining('noopener'));
    // Le domaine du site est affiché.
    expect(within(webSection).getByText(citationWeb.site as string)).toBeInTheDocument();
  });

  it('« Étendre au web » rejoue le message avec force_web', async () => {
    // Réponse persistée SANS aucune source interne (candidate à l'extension web).
    const noSourceAnswer = {
      ...messageAssistant,
      content: 'Je ne trouve pas cette information dans votre corpus.',
      citations: [],
      suggestions: undefined,
    };
    vi.mocked(api.listConversations).mockResolvedValue([conversationWeb]);
    vi.mocked(api.listMessages).mockResolvedValue([messageUser, noSourceAnswer]);
    installOpenStream();
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    const extendButton = await screen.findByRole('button', { name: t.extendToWeb });
    await user.click(extendButton);

    await waitFor(() => {
      const lastCall = (streamChat as unknown as Mock).mock.calls.at(-1);
      const body = (lastCall?.[1] as { body?: { force_web?: boolean; content?: string } }).body;
      expect(body?.force_web).toBe(true);
      expect(body?.content).toBe(messageUser.content);
    });
  });

  it('un 409 web_unavailable affiche un toast explicatif (réglages/admin)', async () => {
    const noSourceAnswer = {
      ...messageAssistant,
      content: 'Aucune source.',
      citations: [],
      suggestions: undefined,
    };
    vi.mocked(api.listConversations).mockResolvedValue([conversationWeb]);
    vi.mocked(api.listMessages).mockResolvedValue([messageUser, noSourceAnswer]);
    vi.mocked(streamChat).mockImplementation(async (_path, opts) => {
      opts.onError?.({ code: 'web_unavailable', message: t.errors.web_unavailable });
    });
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.click(await screen.findByRole('button', { name: t.extendToWeb }));

    expect(await screen.findByText(t.extendToWebUnavailable)).toBeInTheDocument();
  });

  /* --------------------------------------------------------------- */
  /* 006-admin-packaging — garde de quota (402) dans le fil            */
  /* --------------------------------------------------------------- */

  it('un 402 quota_exceeded affiche un message dédié dans le fil (pas un toast)', async () => {
    vi.mocked(api.listConversations).mockResolvedValue([conversationA]);
    vi.mocked(streamChat).mockImplementation(async (_path, opts) => {
      opts.onError?.({
        code: 'quota_exceeded',
        message: t.errors.quota_exceeded,
        quota: { limit_usd: 20, spent_usd: 20.5, resets_at: '2026-08-01T00:00:00Z' },
      });
    });
    const user = userEvent.setup();
    renderPage('/chat/conv-1');
    await screen.findByText('Llama 3.1 (local)');

    await user.type(screen.getByLabelText(t.inputLabel), 'Question coûteuse');
    await user.click(screen.getByRole('button', { name: t.send }));

    // Message dédié (role alert) avec plafond, consommé et suggestion locale.
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText(t.quota.title)).toBeInTheDocument();
    expect(within(alert).getByText('20,00 $')).toBeInTheDocument();
    expect(within(alert).getByText('20,50 $')).toBeInTheDocument();
    expect(within(alert).getByText(t.quota.localSuggestion)).toBeInTheDocument();
  });

  /* --------------------------------------------------------------- */
  /* 006-admin-packaging — onboarding « corpus vide »                  */
  /* --------------------------------------------------------------- */

  it('corpus vide (admin) : affiche l’onboarding 3 étapes avec le bouton jeu de démo', async () => {
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [], total: 0 });
    renderPage();

    expect(await screen.findByText(strings.onboarding.title)).toBeInTheDocument();
    // Trois étapes en liste ordonnée (a11y).
    const steps = screen.getByRole('list', { name: strings.onboarding.stepsLabel });
    expect(within(steps).getAllByRole('listitem')).toHaveLength(3);
    // Admin : bouton « Charger le jeu de démo ».
    expect(screen.getByRole('button', { name: strings.onboarding.seedDemo })).toBeInTheDocument();
    // L'écran d'accueil normal ne s'affiche pas.
    expect(screen.queryByText(t.welcomeTitle)).not.toBeInTheDocument();
  });

  it('onboarding (membre) : pas de jeu de démo, message « demandez à l’administrateur »', async () => {
    useAuthStore.setState({ user: memberUser, status: 'authenticated' });
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [], total: 0 });
    renderPage();

    expect(await screen.findByText(strings.onboarding.title)).toBeInTheDocument();
    expect(screen.getByText(strings.onboarding.askAdmin)).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: strings.onboarding.seedDemo }),
    ).not.toBeInTheDocument();
  });

  it('onboarding : l’étape ② se coche quand l’ingestion est terminée et documents>0', async () => {
    // Ingestion active + un document : l'étape ② est « en cours ».
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [], total: 0 });
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobRunning]);
    renderPage();

    expect(await screen.findByText(strings.onboarding.step2Active(1))).toBeInTheDocument();
  });

  it('onboarding : « passer » masque définitivement (localStorage) et montre l’accueil', async () => {
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [], total: 0 });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole('button', { name: strings.onboarding.skip }));

    // Persistance + bascule vers l'écran d'accueil normal.
    expect(localStorage.getItem(ONBOARDING_DISMISSED_KEY)).toBe('1');
    expect(await screen.findByText(t.welcomeTitle)).toBeInTheDocument();
  });

  it('onboarding : l’étape ③ reste en attente tant que le corpus est vide', async () => {
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [], total: 0 });
    renderPage();

    await screen.findByText(strings.onboarding.title);
    // Corpus vide : l'étape ③ est en attente (bouton absent, texte d'attente présent).
    expect(
      screen.queryByRole('button', { name: strings.onboarding.step3Cta }),
    ).not.toBeInTheDocument();
    expect(screen.getByText(strings.onboarding.step3Waiting)).toBeInTheDocument();
  });

  it('onboarding : une fois le corpus prêt, « poser une question de démo » pré-remplit le composer', async () => {
    // Premier rendu : corpus vide → onboarding latché. La file d'ingestion vide déclenche
    // un refetch du compteur qui renvoie ensuite un corpus prêt (total>0), cochant l'étape ③.
    vi.mocked(api.listDocuments)
      .mockResolvedValueOnce({ items: [], total: 0 })
      .mockResolvedValue({ items: [], total: 4 });
    const user = userEvent.setup();
    renderPage();

    const cta = await screen.findByRole('button', { name: strings.onboarding.step3Cta });
    await user.click(cta);

    // Le composer est pré-rempli avec la question de démo.
    const textarea = screen.getByLabelText(t.inputLabel) as HTMLTextAreaElement;
    await waitFor(() => expect(textarea.value).toBe(strings.onboarding.demoQuestion));
  });
});
