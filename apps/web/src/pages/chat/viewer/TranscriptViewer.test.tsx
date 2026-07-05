import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../../lib/api';
import { citationAudio, transcript } from '../../../test/fixtures';
import { TranscriptViewer } from './TranscriptViewer';

vi.mock('../../../lib/api', () => ({
  api: { getTranscript: vi.fn() },
  setAccessToken: vi.fn(),
  configureApi: vi.fn(),
  refreshSession: vi.fn(),
}));

function renderViewer() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <TranscriptViewer citation={citationAudio} />
    </QueryClientProvider>,
  );
}

describe('TranscriptViewer (US4 — timecode)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getTranscript).mockResolvedValue(transcript);
  });

  it('charge le transcript et met en évidence le segment cité (chunk/timecode)', async () => {
    // rAF déterministe : exécute immédiatement le callback de scroll.
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      cb(0);
      return 0;
    });
    const scrollSpy = vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(() => {});
    renderViewer();

    await waitFor(() => expect(api.getTranscript).toHaveBeenCalledWith('d-2', 1));

    // Tous les segments sont listés.
    expect(await screen.findByText('Point sur la feuille de route produit.')).toBeInTheDocument();
    expect(screen.getByText('Introduction et ordre du jour.')).toBeInTheDocument();

    // Le segment cité (chunk_id ch-2, timecode 75-128) porte aria-current.
    const cited = screen
      .getByText('Point sur la feuille de route produit.')
      .closest('li');
    expect(cited).toHaveAttribute('aria-current', 'true');
    // Le timecode du segment cité est affiché (01:15 pour 75 s).
    expect(screen.getByText('01:15')).toBeInTheDocument();

    // Il a scrollé jusqu'au segment cité.
    await waitFor(() => expect(scrollSpy).toHaveBeenCalled());
    scrollSpy.mockRestore();
  });

  it('affiche un état vide quand le transcript est absent', async () => {
    vi.mocked(api.getTranscript).mockResolvedValue({ segments: [] });
    renderViewer();
    expect(
      await screen.findByText('Aucun transcript disponible pour ce document.'),
    ).toBeInTheDocument();
  });
});
