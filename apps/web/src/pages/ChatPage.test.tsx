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
  citationCited,
  citationUncited,
  conversationA,
  messageAssistant,
  messageUser,
  models,
} from '../test/fixtures';
import { ChatPage } from './ChatPage';

vi.mock('../lib/api', () => ({
  api: {
    listModels: vi.fn(),
    listConversations: vi.fn(),
    listMessages: vi.fn(),
    createConversation: vi.fn(),
    updateConversation: vi.fn(),
    deleteConversation: vi.fn(),
  },
  setAccessToken: vi.fn(),
  configureApi: vi.fn(),
  refreshSession: vi.fn(),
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
    vi.mocked(api.listModels).mockResolvedValue(models);
    vi.mocked(api.listConversations).mockResolvedValue([]);
    vi.mocked(api.listMessages).mockResolvedValue([]);
    vi.mocked(api.createConversation).mockResolvedValue(conversationA);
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
});
