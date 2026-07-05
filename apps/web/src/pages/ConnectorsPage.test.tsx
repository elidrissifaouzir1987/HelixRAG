import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { ApiError } from '../lib/errors';
import { strings } from '../lib/strings';
import { useAuthStore } from '../stores/auth';
import {
  adminUser,
  collectionA,
  connectors,
  jobDone,
  jobFailed,
  jobRunning,
  memberUser,
  runError,
  runSuccess,
  sourceFolder,
  sourceGdriveUnauthorized,
} from '../test/fixtures';
import { ConnectorsPage } from './ConnectorsPage';

vi.mock('../lib/api', () => ({
  api: {
    listIngestJobs: vi.fn(),
    retryIngestJob: vi.fn(),
    listConnectors: vi.fn(),
    listSources: vi.fn(),
    listCollections: vi.fn(),
    createSource: vi.fn(),
    updateSource: vi.fn(),
    deleteSource: vi.fn(),
    syncSource: vi.fn(),
    listSourceRuns: vi.fn(),
    authorizeGdrive: vi.fn(),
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

const t = strings.connectors;

describe('ConnectorsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ user: adminUser, status: 'authenticated' });
    vi.mocked(api.listSources).mockResolvedValue([]);
    vi.mocked(api.listConnectors).mockResolvedValue(connectors);
    vi.mocked(api.listCollections).mockResolvedValue([collectionA]);
    vi.mocked(api.listSourceRuns).mockResolvedValue([]);
  });

  /* ---------------- File d'ingestion (existant) ---------------- */

  it('affiche la progression d’un job en cours', async () => {
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobRunning]);
    renderPage();

    expect(await screen.findByText('rapport-annuel-2025.pdf')).toBeInTheDocument();
    const bar = screen.getByRole('progressbar', {
      name: t.progressLabel('rapport-annuel-2025.pdf'),
    });
    expect(bar).toHaveAttribute('aria-valuenow', '40');
    expect(screen.getByText(t.stages.extract)).toBeInTheDocument();
  });

  it('propose de relancer un job en échec et affiche son erreur repliable', async () => {
    const user = userEvent.setup();
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobFailed]);
    vi.mocked(api.retryIngestJob).mockResolvedValue({ ...jobFailed, status: 'pending' });
    renderPage();

    await screen.findByText('archive-corrompue.docx');

    expect(screen.queryByText(jobFailed.error as string)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: t.showError }));
    expect(screen.getByText(jobFailed.error as string)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: t.retryLabel('archive-corrompue.docx') }));
    await waitFor(() => expect(api.retryIngestJob).toHaveBeenCalledWith('j-2'));
    expect(await screen.findByText(t.retryStarted)).toBeInTheDocument();
  });

  it('affiche l’empty state des sources', async () => {
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobDone]);
    vi.mocked(api.listSources).mockResolvedValue([]);
    renderPage();

    expect(await screen.findByText(t.sourcesEmptyTitle)).toBeInTheDocument();
    expect(screen.getByText(t.sourcesEmptyDescriptionAdmin)).toBeInTheDocument();
  });

  it('liste les sources existantes', async () => {
    vi.mocked(api.listIngestJobs).mockResolvedValue([]);
    vi.mocked(api.listSources).mockResolvedValue([sourceFolder]);
    renderPage();

    expect(await screen.findByText('Dossier partagé')).toBeInTheDocument();
    expect(screen.getAllByText(t.sourceStatus.active).length).toBeGreaterThan(0);
  });

  describe('polling conditionnel', () => {
    it('ne relance PAS la file quand aucun job n’est actif', async () => {
      vi.mocked(api.listIngestJobs).mockResolvedValue([jobDone]);
      renderPage();

      await waitFor(() => expect(api.listIngestJobs).toHaveBeenCalledTimes(1));
      await new Promise((resolve) => setTimeout(resolve, 2500));
      expect(api.listIngestJobs).toHaveBeenCalledTimes(1);
    });

    it('relance la file tant qu’un job est actif', async () => {
      vi.mocked(api.listIngestJobs).mockResolvedValue([jobRunning]);
      renderPage();

      await waitFor(() => expect(api.listIngestJobs).toHaveBeenCalledTimes(1));
      await waitFor(() => expect(api.listIngestJobs).toHaveBeenCalledTimes(2), { timeout: 4000 });
    });
  });

  /* ---------------- Ajout d'une source (US3) ---------------- */

  describe('ajout d’une source', () => {
    it('choisit un connecteur puis génère un formulaire depuis son schéma et soumet', async () => {
      const user = userEvent.setup();
      vi.mocked(api.listIngestJobs).mockResolvedValue([]);
      vi.mocked(api.createSource).mockResolvedValue(sourceFolder);
      renderPage();

      // Ouvre le dialog via le CTA d'en-tête.
      await user.click(await screen.findByRole('button', { name: t.addSource }));

      // Étape 1 : cartes de connecteurs (upload exclu, folder/git/gdrive présents).
      expect(await screen.findByText(t.pickConnectorDescription)).toBeInTheDocument();
      const dialog = screen.getByRole('dialog');
      expect(within(dialog).getByText('Dossier surveillé')).toBeInTheDocument();
      expect(within(dialog).queryByText('Upload manuel')).not.toBeInTheDocument();

      // Choisit le connecteur "Dépôt Git".
      await user.click(within(dialog).getByText('Dépôt Git'));

      // Étape 2 : formulaire généré (champ requis "URL du dépôt" issu du schéma).
      expect(await screen.findByText(t.configureConnectorTitle('Dépôt Git'))).toBeInTheDocument();
      const urlField = screen.getByLabelText('URL du dépôt');
      await user.type(urlField, 'https://example.test/app.git');

      // Nom + collection cible.
      await user.type(screen.getByLabelText(t.sourceNameLabel), 'Mon dépôt');
      await user.selectOptions(screen.getByLabelText(t.collectionLabel), collectionA.id);

      await user.click(screen.getByRole('button', { name: t.createSource }));

      await waitFor(() => expect(api.createSource).toHaveBeenCalledTimes(1));
      const payload = vi.mocked(api.createSource).mock.calls[0][0];
      expect(payload).toMatchObject({
        connector_slug: 'git',
        name: 'Mon dépôt',
        collection_id: collectionA.id,
      });
      expect(payload.config).toMatchObject({ repo_url: 'https://example.test/app.git' });
      expect(await screen.findByText(t.sourceCreated)).toBeInTheDocument();
    });

    it('affiche les erreurs 422 champ par champ', async () => {
      const user = userEvent.setup();
      vi.mocked(api.listIngestJobs).mockResolvedValue([]);
      vi.mocked(api.createSource).mockRejectedValue(
        new ApiError('validation_error', 422, 'config.repo_url : URL de dépôt invalide'),
      );
      renderPage();

      await user.click(await screen.findByRole('button', { name: t.addSource }));
      const dialog = screen.getByRole('dialog');
      await user.click(within(dialog).getByText('Dépôt Git'));

      await user.type(screen.getByLabelText('URL du dépôt'), 'pas-une-url');
      await user.type(screen.getByLabelText(t.sourceNameLabel), 'Dépôt cassé');
      await user.selectOptions(screen.getByLabelText(t.collectionLabel), collectionA.id);
      await user.click(screen.getByRole('button', { name: t.createSource }));

      expect(await screen.findByText('URL de dépôt invalide')).toBeInTheDocument();
    });
  });

  /* ---------------- Actions par source (US3) ---------------- */

  describe('actions par source', () => {
    it('synchronise maintenant et gère le 409 sync_in_progress', async () => {
      const user = userEvent.setup();
      vi.mocked(api.listIngestJobs).mockResolvedValue([]);
      vi.mocked(api.listSources).mockResolvedValue([sourceFolder]);
      vi.mocked(api.syncSource).mockRejectedValueOnce(
        new ApiError('sync_in_progress', 409, strings.errors.sync_in_progress),
      );
      renderPage();

      await screen.findByText('Dossier partagé');
      await user.click(screen.getByRole('button', { name: t.sourceMenu('Dossier partagé') }));
      await user.click(await screen.findByRole('menuitem', { name: t.syncNow }));

      await waitFor(() => expect(api.syncSource).toHaveBeenCalledWith('s-1'));
      // Toast info spécifique au 409 (pas le message d'erreur générique).
      expect(await screen.findByText(t.syncAlreadyRunning)).toBeInTheDocument();
    });

    it('met en pause une source active', async () => {
      const user = userEvent.setup();
      vi.mocked(api.listIngestJobs).mockResolvedValue([]);
      vi.mocked(api.listSources).mockResolvedValue([sourceFolder]);
      vi.mocked(api.updateSource).mockResolvedValue({ ...sourceFolder, status: 'paused' });
      renderPage();

      await screen.findByText('Dossier partagé');
      await user.click(screen.getByRole('button', { name: t.sourceMenu('Dossier partagé') }));
      await user.click(await screen.findByRole('menuitem', { name: t.pause }));

      await waitFor(() =>
        expect(api.updateSource).toHaveBeenCalledWith('s-1', { status: 'paused' }),
      );
      expect(await screen.findByText(t.sourcePaused)).toBeInTheDocument();
    });
  });

  /* ---------------- Runs dépliables (US3) ---------------- */

  it('déplie l’historique des runs d’une source', async () => {
    const user = userEvent.setup();
    vi.mocked(api.listIngestJobs).mockResolvedValue([]);
    vi.mocked(api.listSources).mockResolvedValue([sourceFolder]);
    vi.mocked(api.listSourceRuns).mockResolvedValue([runSuccess, runError]);
    renderPage();

    await screen.findByText('Dossier partagé');
    await user.click(screen.getByRole('button', { name: t.runsToggle }));

    await waitFor(() => expect(api.listSourceRuns).toHaveBeenCalledWith('s-1', { limit: 10 }));
    // Un run réussi + un run en erreur avec son erreur repliable.
    expect(await screen.findByText(t.runStatus.success)).toBeInTheDocument();
    expect(screen.getByText(t.runStatus.error)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: t.showRunError }));
    expect(screen.getByText(runError.error as string)).toBeInTheDocument();
  });

  /* ---------------- Autorisation Google Drive (US3) ---------------- */

  it('affiche l’encart d’autorisation gdrive et soumet le code', async () => {
    const user = userEvent.setup();
    vi.mocked(api.listIngestJobs).mockResolvedValue([]);
    vi.mocked(api.listSources).mockResolvedValue([sourceGdriveUnauthorized]);
    vi.mocked(api.authorizeGdrive).mockResolvedValue(undefined);
    renderPage();

    await screen.findByText('Drive équipe');
    expect(screen.getByText(t.gdriveAuthTitle)).toBeInTheDocument();
    const link = screen.getByRole('link', { name: t.gdriveOpenAuth });
    expect(link).toHaveAttribute('href', sourceGdriveUnauthorized.config.authorize_url);

    await user.type(screen.getByLabelText(t.gdriveCodeLabel), 'code-oauth-123');
    await user.click(screen.getByRole('button', { name: t.gdriveAuthorize }));

    await waitFor(() =>
      expect(api.authorizeGdrive).toHaveBeenCalledWith('s-3', 'code-oauth-123'),
    );
    expect(await screen.findByText(t.gdriveAuthorized)).toBeInTheDocument();
  });

  /* ---------------- Permissions : lecteur/member ---------------- */

  it('cache les actions admin pour un membre', async () => {
    useAuthStore.setState({ user: memberUser, status: 'authenticated' });
    vi.mocked(api.listIngestJobs).mockResolvedValue([]);
    vi.mocked(api.listSources).mockResolvedValue([sourceFolder]);
    renderPage();

    await screen.findByText('Dossier partagé');
    // Aucun bouton "Ajouter une source" ni menu d'actions.
    expect(screen.queryByRole('button', { name: t.addSource })).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: t.sourceMenu('Dossier partagé') }),
    ).not.toBeInTheDocument();
    // Le statut reste visible (lecture seule).
    expect(screen.getByText(t.sourceStatus.active)).toBeInTheDocument();
  });
});
