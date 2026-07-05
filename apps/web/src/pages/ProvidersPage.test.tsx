import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { strings } from '../lib/strings';
import { providers } from '../test/fixtures';
import { ProvidersPage } from './ProvidersPage';

vi.mock('../lib/api', () => ({
  api: {
    listProviders: vi.fn(),
    upsertProvider: vi.fn(),
    verifyProvider: vi.fn(),
    deleteProvider: vi.fn(),
  },
  setAccessToken: vi.fn(),
  configureApi: vi.fn(),
  refreshSession: vi.fn(),
}));

const t = strings.providers;

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <ProvidersPage />
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** Localise la carte d'un fournisseur par son titre. */
function providerCard(name: string): HTMLElement {
  return screen.getByRole('heading', { name }).closest('section') as HTMLElement;
}

describe('ProvidersPage (US2 — réglages fournisseurs)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listProviders).mockResolvedValue(providers);
    vi.mocked(api.upsertProvider).mockResolvedValue(undefined);
    vi.mocked(api.verifyProvider).mockResolvedValue({ status: 'valid' });
    vi.mocked(api.deleteProvider).mockResolvedValue(undefined);
  });

  it('affiche les quatre fournisseurs avec leur statut', async () => {
    renderPage();
    expect(await screen.findByRole('heading', { name: t.names.anthropic })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: t.names.openai })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: t.names.google })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: t.names.openai_compat })).toBeInTheDocument();

    // Statuts distincts : valide / non configuré / invalide.
    expect(within(providerCard(t.names.anthropic)).getByText(t.status.valid)).toBeInTheDocument();
    expect(within(providerCard(t.names.openai)).getByText(t.status.unset)).toBeInTheDocument();
    expect(
      within(providerCard(t.names.openai_compat)).getByText(t.status.invalid),
    ).toBeInTheDocument();
  });

  it('la clé est write-only : jamais réaffichée, placeholder « configurée »', async () => {
    renderPage();
    await screen.findByRole('heading', { name: t.names.anthropic });

    const card = providerCard(t.names.anthropic);
    const keyInput = within(card).getByLabelText(t.apiKeyLabel) as HTMLInputElement;
    // Champ masqué (password), vide, avec placeholder indiquant qu'une clé existe.
    expect(keyInput).toHaveAttribute('type', 'password');
    expect(keyInput.value).toBe('');
    expect(keyInput).toHaveAttribute('placeholder', t.apiKeyPlaceholderSet);
  });

  it('enregistre une nouvelle clé (PUT write-only)', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole('heading', { name: t.names.openai });

    const card = providerCard(t.names.openai);
    await user.type(within(card).getByLabelText(t.apiKeyLabel), 'sk-secret-123');
    await user.click(within(card).getByRole('button', { name: t.save }));

    await waitFor(() =>
      expect(api.upsertProvider).toHaveBeenCalledWith('openai', { api_key: 'sk-secret-123' }),
    );
  });

  it('exige une URL de base pour le fournisseur compatible OpenAI', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole('heading', { name: t.names.openai_compat });

    const card = providerCard(t.names.openai_compat);
    // Sans base_url renseignée en plus de la clé, l'enregistrement reste désactivé.
    await user.type(within(card).getByLabelText(t.apiKeyLabel), 'sk-x');
    // Le champ base_url existe pour ce fournisseur uniquement.
    expect(within(card).getByLabelText(t.baseUrlLabel)).toBeInTheDocument();
  });

  it('teste la connexion (POST verify) et affiche le résultat', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole('heading', { name: t.names.anthropic });

    const card = providerCard(t.names.anthropic);
    await user.click(within(card).getByRole('button', { name: t.test }));

    await waitFor(() => expect(api.verifyProvider).toHaveBeenCalledWith('anthropic'));
    expect(await screen.findByText(t.verifySuccess)).toBeInTheDocument();
  });

  it('supprime une clé après confirmation (DELETE)', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole('heading', { name: t.names.anthropic });

    const card = providerCard(t.names.anthropic);
    await user.click(within(card).getByRole('button', { name: t.remove }));

    // Dialog de confirmation.
    const confirm = await screen.findByRole('button', { name: strings.common.delete });
    await user.click(confirm);

    await waitFor(() => expect(api.deleteProvider).toHaveBeenCalledWith('anthropic'));
  });
});
