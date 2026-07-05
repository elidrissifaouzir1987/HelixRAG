import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../lib/api';
import { strings } from '../lib/strings';
import { chunkAudio, chunkTable, documentDetail } from '../test/fixtures';
import { DocumentDetailPage } from './DocumentDetailPage';

vi.mock('../lib/api', () => ({
  api: {
    getDocument: vi.fn(),
    listChunks: vi.fn(),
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
      <MemoryRouter initialEntries={['/library/d-1']}>
        <Routes>
          <Route path="/library/:id" element={<DocumentDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('DocumentDetailPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('affiche les métadonnées, localisations et versions avec la version courante', async () => {
    vi.mocked(api.getDocument).mockResolvedValue(documentDetail);
    vi.mocked(api.listChunks).mockResolvedValue({ items: [], total: 0 });
    renderPage();

    expect(await screen.findByRole('heading', { name: 'Rapport annuel 2025' })).toBeInTheDocument();
    // Deux localisations.
    expect(screen.getByText('Drive équipe')).toBeInTheDocument();
    expect(screen.getByText('/Finance/rapport-annuel-2025.pdf')).toBeInTheDocument();
    // Badge « courante » sur la dernière version.
    expect(screen.getByText(strings.document.currentVersion)).toBeInTheDocument();
    expect(screen.getByText(strings.document.versionItem(2))).toBeInTheDocument();
  });

  it('affiche les passages avec leur ancrage (section/page et timecode)', async () => {
    vi.mocked(api.getDocument).mockResolvedValue(documentDetail);
    vi.mocked(api.listChunks).mockResolvedValue({
      items: [chunkTable, chunkAudio],
      total: 2,
    });
    renderPage();

    // Badge kind du passage tableau.
    expect(await screen.findByText(strings.document.chunkKinds.table)).toBeInTheDocument();
    // Fil d'ariane du section_path + page dans le même ancrage.
    expect(screen.getByText(/Résultats.*Chiffre d’affaires/)).toBeInTheDocument();
    expect(screen.getByText(new RegExp(strings.document.pageLabel(4)))).toBeInTheDocument();
    // Timecode mm:ss du passage audio (75s → 128s = 01:15 – 02:08).
    expect(screen.getByText('01:15 – 02:08')).toBeInTheDocument();
  });

  it('affiche l’état d’erreur du document', async () => {
    vi.mocked(api.getDocument).mockRejectedValue(new Error('boom'));
    vi.mocked(api.listChunks).mockResolvedValue({ items: [], total: 0 });
    renderPage();

    expect(await screen.findByText(strings.document.loadError)).toBeInTheDocument();
  });
});
