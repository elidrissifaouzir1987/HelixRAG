import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { strings } from '../lib/strings';
import { webSettings, webSettingsNone } from '../test/fixtures';
import { WebSettingsPage } from './WebSettingsPage';

vi.mock('../lib/api', () => ({
  api: {
    getWebSettings: vi.fn(),
    updateWebSettings: vi.fn(),
    testWebSettings: vi.fn(),
  },
  setAccessToken: vi.fn(),
  configureApi: vi.fn(),
  refreshSession: vi.fn(),
}));

const t = strings.webSettings;

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <WebSettingsPage />
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('WebSettingsPage (005 — réglages recherche web)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getWebSettings).mockResolvedValue(webSettings);
    vi.mocked(api.updateWebSettings).mockResolvedValue(undefined);
    vi.mocked(api.testWebSettings).mockResolvedValue({ ok: true, results: 4, provider: 'searxng' });
  });

  it('affiche le fournisseur courant, l’URL SearXNG et le seuil', async () => {
    renderPage();
    await screen.findByRole('radio', { name: t.providerNames.none });

    // Le fournisseur SearXNG est le choix actif (radio coché).
    expect(screen.getByRole('radio', { name: t.providerNames.searxng })).toHaveAttribute(
      'aria-checked',
      'true',
    );
    // Le champ URL SearXNG est visible et prérempli.
    expect(screen.getByLabelText(t.searxngUrlLabel)).toHaveValue('https://searxng.example');
    // Le seuil affiche sa valeur.
    expect(screen.getByText(t.thresholdValue(0.15))).toBeInTheDocument();
  });

  it('la clé Brave est write-only (masquée, jamais réaffichée)', async () => {
    vi.mocked(api.getWebSettings).mockResolvedValue({
      ...webSettings,
      provider: 'brave',
      searxng_url: null,
      has_brave_key: true,
    });
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole('radio', { name: t.providerNames.none });

    const keyInput = screen.getByLabelText(t.braveKeyLabel) as HTMLInputElement;
    expect(keyInput).toHaveAttribute('type', 'password');
    expect(keyInput.value).toBe('');
    expect(keyInput).toHaveAttribute('placeholder', t.braveKeyPlaceholderSet);

    // Enregistrer avec une nouvelle clé → PUT porte brave_api_key.
    await user.type(keyInput, 'brave-secret');
    await user.click(screen.getByRole('button', { name: t.save }));
    await waitFor(() =>
      expect(api.updateWebSettings).toHaveBeenCalledWith(
        expect.objectContaining({ provider: 'brave', brave_api_key: 'brave-secret' }),
      ),
    );
  });

  it('« Tester » lance une recherche de test et affiche le résultat', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole('radio', { name: t.providerNames.none });

    await user.click(screen.getByRole('button', { name: t.test }));
    await waitFor(() => expect(api.testWebSettings).toHaveBeenCalled());
    expect(await screen.findByText(t.testSuccess(4))).toBeInTheDocument();
  });

  it('« Tester » est désactivé sans fournisseur configuré', async () => {
    vi.mocked(api.getWebSettings).mockResolvedValue(webSettingsNone);
    renderPage();
    await screen.findByRole('radio', { name: t.providerNames.none });

    expect(screen.getByRole('button', { name: t.test })).toBeDisabled();
    // Le champ seuil disparaît quand le fournisseur est « none ».
    expect(screen.queryByLabelText(t.thresholdLabel)).not.toBeInTheDocument();
  });
});
