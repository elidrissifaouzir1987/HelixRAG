import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { strings } from '../lib/strings';
import { adminStats } from '../test/fixtures';
import { AdminPage } from './AdminPage';

vi.mock('../lib/api', () => ({
  api: {
    getAdminStats: vi.fn(),
    getQuota: vi.fn(),
    updateQuota: vi.fn(),
    updateUserQuota: vi.fn(),
  },
  setAccessToken: vi.fn(),
  configureApi: vi.fn(),
  refreshSession: vi.fn(),
}));

const t = strings.admin;

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AdminPage />
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('AdminPage (006 — tableau de bord)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAdminStats).mockResolvedValue(adminStats);
    vi.mocked(api.getQuota).mockResolvedValue({ default_monthly_usd: 50 });
    vi.mocked(api.updateQuota).mockResolvedValue(undefined);
    vi.mocked(api.updateUserQuota).mockResolvedValue(undefined);
  });

  it('affiche les volumes, les coûts par modèle et la santé', async () => {
    renderPage();

    // Volumes.
    expect(await screen.findByText(t.volumeDocuments)).toBeInTheDocument();
    expect(screen.getByText('128')).toBeInTheDocument();
    expect(screen.getByText('3 540')).toBeInTheDocument();

    // Coût du mois en avant.
    expect(screen.getByText('12,40 $')).toBeInTheDocument();
    // Micro-barre SVG par modèle : accessible via role img + libellé coût.
    expect(
      screen.getByRole('img', { name: t.costBarLabel('anthropic/claude', '9,10 $') }),
    ).toBeInTheDocument();

    // Santé : Ollama down.
    const ollamaRow = screen.getByText(t.healthOllama).closest('div') as HTMLElement;
    expect(within(ollamaRow).getByText(t.healthDown)).toBeInTheDocument();
  });

  it('affiche la qualité : taux sans source, top documents cliquables, questions', async () => {
    renderPage();

    expect(await screen.findByText(t.noSourceRateLabel)).toBeInTheDocument();
    // 0.12 → 12 %.
    expect(screen.getByText('12')).toBeInTheDocument();

    // Top document cliquable vers /library/:id.
    const docLink = screen.getByRole('link', { name: /Rapport annuel 2025/ });
    expect(docLink).toHaveAttribute('href', '/library/d-1');

    // Une question récente est tronquée mais présente.
    expect(
      screen.getByText('Quels sont les résultats du dernier trimestre ?'),
    ).toBeInTheDocument();
  });

  it('édite le quota d’un utilisateur inline → PUT /admin/users/{id}/quota', async () => {
    const user = userEvent.setup();
    renderPage();

    // Ouvre l'édition inline pour le membre (quota 20).
    await user.click(await screen.findByRole('button', { name: t.editQuotaLabel('membre@omniscia.test') }));

    const input = screen.getByLabelText(t.editQuotaLabel('membre@omniscia.test'));
    const form = input.closest('form') as HTMLElement;
    await user.clear(input);
    await user.type(input, '35,50');
    await user.click(within(form).getByRole('button', { name: t.saveQuota }));

    await waitFor(() =>
      expect(api.updateUserQuota).toHaveBeenCalledWith('u-member', 35.5),
    );
  });

  it('un quota vidé remet l’utilisateur sur le quota global (null)', async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole('button', { name: t.editQuotaLabel('membre@omniscia.test') }));
    const input = screen.getByLabelText(t.editQuotaLabel('membre@omniscia.test'));
    const form = input.closest('form') as HTMLElement;
    await user.clear(input);
    await user.click(within(form).getByRole('button', { name: t.saveQuota }));

    await waitFor(() => expect(api.updateUserQuota).toHaveBeenCalledWith('u-member', null));
  });

  it('enregistre le quota global → PUT /admin/quota', async () => {
    const user = userEvent.setup();
    renderPage();

    // Le champ global reflète la valeur serveur (50).
    const input = (await screen.findByLabelText(t.globalQuotaLabel)) as HTMLInputElement;
    await waitFor(() => expect(input.value).toBe('50'));

    await user.clear(input);
    await user.type(input, '80');
    await user.click(screen.getByRole('button', { name: strings.common.save }));

    await waitFor(() => expect(api.updateQuota).toHaveBeenCalledWith(80));
  });

  it('affiche une erreur récupérable si le chargement échoue', async () => {
    vi.mocked(api.getAdminStats).mockRejectedValue(new Error('boom'));
    renderPage();
    expect(await screen.findByText(t.loadError)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: strings.common.retry })).toBeInTheDocument();
  });
});
