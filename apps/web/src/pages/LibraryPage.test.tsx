import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { strings } from '../lib/strings';
import { collectionA, documentAudio, documentPdf, jobRunning } from '../test/fixtures';
import { LibraryPage } from './LibraryPage';

vi.mock('../lib/api', () => ({
  api: {
    listCollections: vi.fn(),
    listDocuments: vi.fn(),
    listIngestJobs: vi.fn(),
    uploadFiles: vi.fn(),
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
      <MemoryRouter initialEntries={['/library']}>
        <LibraryPage />
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('LibraryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listCollections).mockResolvedValue([collectionA]);
    vi.mocked(api.listIngestJobs).mockResolvedValue([]);
  });

  it('affiche des skeletons puis la liste des documents', async () => {
    vi.mocked(api.listDocuments).mockResolvedValue({
      items: [documentPdf, documentAudio],
      total: 2,
    });
    renderPage();

    expect(screen.getAllByTestId('skeleton').length).toBeGreaterThan(0);

    expect(await screen.findByText('Rapport annuel 2025')).toBeInTheDocument();
    expect(screen.getByText('Réunion produit — mars')).toBeInTheDocument();
    expect(screen.queryAllByTestId('skeleton')).toHaveLength(0);
    // Le document retiré porte son badge (« Retiré » apparaît aussi dans le filtre d'état).
    expect(screen.getAllByText(strings.library.statusRemoved).length).toBeGreaterThan(1);
  });

  it('affiche l’empty state avec CTA quand aucun document', async () => {
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [], total: 0 });
    renderPage();

    expect(await screen.findByText(strings.library.emptyTitle)).toBeInTheDocument();
    expect(
      screen.getAllByRole('button', { name: new RegExp(strings.library.importCta) }).length,
    ).toBeGreaterThan(0);
  });

  it('affiche un bandeau discret avec lien vers la file quand des jobs sont actifs', async () => {
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [documentPdf], total: 1 });
    vi.mocked(api.listIngestJobs).mockResolvedValue([jobRunning]);
    renderPage();

    expect(await screen.findByText(/Ingestion en cours/)).toBeInTheDocument();
    const link = screen.getByRole('link', { name: strings.library.viewQueue });
    expect(link).toHaveAttribute('href', '/connectors');
  });

  it('déclenche un upload multipart et un toast de succès depuis le dialog', async () => {
    const user = userEvent.setup();
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [documentPdf], total: 1 });
    vi.mocked(api.uploadFiles).mockResolvedValue({ jobs: [jobRunning] });
    renderPage();

    await screen.findByText('Rapport annuel 2025');

    // Ouvre le dialog d'import (bouton d'en-tête).
    await user.click(
      screen.getAllByRole('button', { name: new RegExp(strings.library.importCta) })[0],
    );

    const dialog = await screen.findByRole('dialog');
    // Sélectionne la collection.
    await user.selectOptions(
      within(dialog).getByLabelText(strings.library.collectionLabel),
      'c-1',
    );

    // Dépose un fichier via l'input caché.
    const file = new File(['contenu'], 'note.txt', { type: 'text/plain' });
    const input = within(dialog).getByLabelText(strings.library.dropzoneLabel, {
      selector: 'input',
    });
    await user.upload(input, file);
    expect(within(dialog).getByText('note.txt')).toBeInTheDocument();

    await user.click(within(dialog).getByRole('button', { name: strings.library.submitImport }));

    await waitFor(() =>
      expect(api.uploadFiles).toHaveBeenCalledWith('c-1', [expect.any(File)]),
    );
    expect(await screen.findByText(/en cours d’ingestion/)).toBeInTheDocument();
  });

  it('applique le filtre de recherche par titre (debounce)', async () => {
    const user = userEvent.setup();
    vi.mocked(api.listDocuments).mockResolvedValue({ items: [documentPdf], total: 1 });
    renderPage();

    await screen.findByText('Rapport annuel 2025');

    await user.type(screen.getByLabelText(strings.library.searchLabel), 'rapport');

    await waitFor(
      () =>
        expect(api.listDocuments).toHaveBeenCalledWith(
          expect.objectContaining({ q: 'rapport' }),
        ),
      { timeout: 1500 },
    );
  });
});
