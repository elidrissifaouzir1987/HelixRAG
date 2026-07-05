import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { strings } from '../lib/strings';
import { jobDone, jobFailed, jobRunning, sourceFolder } from '../test/fixtures';
import { ConnectorsPage } from './ConnectorsPage';

vi.mock('../lib/api', () => ({
  api: {
    listIngestJobs: vi.fn(),
    retryIngestJob: vi.fn(),
    listSources: vi.fn(),
  },
  setAccessToken: vi.fn(),
  configureApi: vi.fn(),
  refreshSession: vi.fn(),
}));

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/connectors']}>
        <ConnectorsPage />
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('ConnectorsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listSources).mockResolvedValue([]);
  });

  it('affiche la progression d’un job en cours', async () => {
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobRunning]);
    renderPage();

    expect(await screen.findByText('rapport-annuel-2025.pdf')).toBeInTheDocument();
    const bar = screen.getByRole('progressbar', {
      name: strings.connectors.progressLabel('rapport-annuel-2025.pdf'),
    });
    expect(bar).toHaveAttribute('aria-valuenow', '40');
    // Étape traduite.
    expect(screen.getByText(strings.connectors.stages.extract)).toBeInTheDocument();
  });

  it('propose de relancer un job en échec et affiche son erreur repliable', async () => {
    const user = userEvent.setup();
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobFailed]);
    vi.mocked(api.retryIngestJob).mockResolvedValue({ ...jobFailed, status: 'pending' });
    renderPage();

    await screen.findByText('archive-corrompue.docx');

    // Erreur repliée par défaut, dépliée au clic.
    expect(screen.queryByText(jobFailed.error as string)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: strings.connectors.showError }));
    expect(screen.getByText(jobFailed.error as string)).toBeInTheDocument();

    // Relance.
    await user.click(
      screen.getByRole('button', { name: strings.connectors.retryLabel('archive-corrompue.docx') }),
    );
    await waitFor(() => expect(api.retryIngestJob).toHaveBeenCalledWith('j-2'));
    expect(await screen.findByText(strings.connectors.retryStarted)).toBeInTheDocument();
  });

  it('affiche l’empty state des sources en lecture seule', async () => {
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobDone]);
    vi.mocked(api.listSources).mockResolvedValue([]);
    renderPage();

    expect(await screen.findByText(strings.connectors.sourcesEmptyTitle)).toBeInTheDocument();
    expect(screen.getByText(strings.connectors.sourcesEmptyDescription)).toBeInTheDocument();
  });

  it('liste les sources existantes', async () => {
    vi.mocked(api.listIngestJobs).mockResolvedValue([]);
    vi.mocked(api.listSources).mockResolvedValue([sourceFolder]);
    renderPage();

    expect(await screen.findByText('Dossier partagé')).toBeInTheDocument();
    expect(screen.getByText(strings.connectors.sourceStatus.active)).toBeInTheDocument();
  });

  describe('polling conditionnel', () => {
    it('ne relance PAS la file quand aucun job n’est actif', async () => {
      // Uniquement des jobs terminés → aucun polling (refetchInterval = false).
      vi.mocked(api.listIngestJobs).mockResolvedValue([jobDone]);
      renderPage();

      await waitFor(() => expect(api.listIngestJobs).toHaveBeenCalledTimes(1));

      // Laisse s'écouler plus de deux intervalles : aucun nouvel appel ne doit survenir.
      await new Promise((resolve) => setTimeout(resolve, 2500));
      expect(api.listIngestJobs).toHaveBeenCalledTimes(1);
    });

    it('relance la file tant qu’un job est actif', async () => {
      vi.mocked(api.listIngestJobs).mockResolvedValue([jobRunning]);
      renderPage();

      await waitFor(() => expect(api.listIngestJobs).toHaveBeenCalledTimes(1));

      // Le job restant actif, un refetch (2 s) doit se produire.
      await waitFor(() => expect(api.listIngestJobs).toHaveBeenCalledTimes(2), { timeout: 4000 });
    });
  });
});
