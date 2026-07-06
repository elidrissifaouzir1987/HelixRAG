import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Toaster } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { ApiError } from '../lib/errors';
import { strings } from '../lib/strings';
import { CHAT_DRAFT_KEY } from './graph/chatDraft';
import {
  adminUser,
  collectionA,
  contradictions,
  entityDetail,
  entityTimeline,
  graphData,
  graphEmpty,
  graphTruncated,
  memberUser,
  relatedDocuments,
} from '../test/fixtures';
import { GraphPage } from './GraphPage';

// force-graph mocké : jsdom n'a pas de canvas exploitable. Le canvas est chargé en
// lazy import par la page (chunk séparé) ; on remplace le module par un stub qui
// expose les nœuds sous forme de boutons cliquables (mêmes props que le vrai).
vi.mock('./graph/GraphCanvas', () => ({
  default: ({
    data,
    onNodeClick,
    styleMode,
    colorMode,
  }: {
    data: { nodes: { id: string; label: string }[] };
    onNodeClick: (node: unknown) => void;
    styleMode?: string;
    colorMode?: string;
  }) => (
    <div data-testid="graph-canvas" data-style={styleMode} data-color={colorMode}>
      {data.nodes.map((node) => (
        <button key={node.id} type="button" onClick={() => onNodeClick(node)}>
          canvas:{node.label}
        </button>
      ))}
    </div>
  ),
}));

vi.mock('../lib/api', async () => {
  const actual = await vi.importActual<typeof import('../lib/api')>('../lib/api');
  return {
    ...actual,
    api: {
      getGraph: vi.fn(),
      getEntity: vi.fn(),
      getEntityTimeline: vi.fn(),
      getRelated: vi.fn(),
      getContradictions: vi.fn(),
      extractEntities: vi.fn(),
      listCollections: vi.fn(),
    },
  };
});

// Store d'auth mocké : bascule admin / member selon les tests.
let currentUser = adminUser;
vi.mock('../stores/auth', () => ({
  useAuthStore: (selector: (state: { user: typeof adminUser }) => unknown) =>
    selector({ user: currentUser }),
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/graph']}>
        <Routes>
          <Route path="/graph" element={<GraphPage />} />
          <Route path="/chat" element={<div>Écran Chat</div>} />
          <Route path="/library/:id" element={<div>Écran Bibliothèque</div>} />
        </Routes>
        <Toaster />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('GraphPage (004-graphe)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    currentUser = adminUser;
    sessionStorage.clear();
    vi.mocked(api.listCollections).mockResolvedValue([collectionA]);
    vi.mocked(api.getGraph).mockResolvedValue(graphData);
    vi.mocked(api.getEntity).mockResolvedValue(entityDetail);
    vi.mocked(api.getEntityTimeline).mockResolvedValue(entityTimeline);
    vi.mocked(api.getRelated).mockResolvedValue(relatedDocuments);
    vi.mocked(api.getContradictions).mockResolvedValue(contradictions);
  });

  it('applique les filtres (type, collection, recherche debounce) → params d’appel', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByTestId('graph-canvas');

    // Type d'entité
    await user.selectOptions(screen.getByLabelText(strings.graph.filterKind), 'person');
    await waitFor(() =>
      expect(api.getGraph).toHaveBeenCalledWith(
        expect.objectContaining({ entity_kind: 'person' }),
      ),
    );

    // Collection
    await user.selectOptions(screen.getByLabelText(strings.graph.filterCollection), 'c-1');
    await waitFor(() =>
      expect(api.getGraph).toHaveBeenCalledWith(
        expect.objectContaining({ collection_id: 'c-1' }),
      ),
    );

    // Recherche par nom (debounce 300 ms)
    await user.type(screen.getByLabelText(strings.graph.searchLabel), 'alice');
    await waitFor(
      () =>
        expect(api.getGraph).toHaveBeenCalledWith(expect.objectContaining({ q: 'alice' })),
      { timeout: 1500 },
    );
  });

  it('bascule sur l’onglet Liste (alternative accessible) triée par degré', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByTestId('graph-canvas');

    await user.click(screen.getByRole('button', { name: strings.graph.viewList }));

    const list = await screen.findByRole('list', { name: strings.graph.viewList });
    const items = within(list).getAllByRole('listitem');
    // Trié par degré décroissant : Alice (5) avant Omniscia (3) avant le document (2).
    expect(within(items[0]).getByText('Alice Martin')).toBeInTheDocument();
    expect(within(items[2]).getByText('Rapport annuel 2025')).toBeInTheDocument();
  });

  it('ouvre le panneau nœud avec mentions ancrées cliquables vers la Bibliothèque', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByTestId('graph-canvas');

    await user.click(screen.getByRole('button', { name: 'canvas:Alice Martin' }));

    // Détails : type, degré, alias
    expect(await screen.findByText(strings.graph.mentionsTitle)).toBeInTheDocument();
    expect(screen.getByText('A. Martin')).toBeInTheDocument();
    expect(screen.getByText(strings.graph.entityDegreeValue(5))).toBeInTheDocument();

    // Mention ancrée cliquable → navigue vers /library/d-1
    const mention = screen.getByRole('link', { name: strings.graph.openMention });
    expect(mention).toHaveAttribute('href', '/library/d-1');
    expect(screen.getByText(/Résultats › Synthèse · Page 7/)).toBeInTheDocument();
  });

  it('Échap ferme le panneau nœud', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByTestId('graph-canvas');

    await user.click(screen.getByRole('button', { name: 'canvas:Alice Martin' }));
    expect(await screen.findByRole('complementary', { name: strings.graph.panelLabel })).toBeInTheDocument();

    await user.keyboard('{Escape}');
    await waitFor(() =>
      expect(
        screen.queryByRole('complementary', { name: strings.graph.panelLabel }),
      ).not.toBeInTheDocument(),
    );
  });

  it('« Poser une question » dépose un brouillon sessionStorage et navigue vers le Chat', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByTestId('graph-canvas');

    await user.click(screen.getByRole('button', { name: 'canvas:Alice Martin' }));
    await screen.findByText(strings.graph.mentionsTitle);

    await user.click(screen.getByRole('button', { name: strings.graph.actionAsk }));

    expect(await screen.findByText('Écran Chat')).toBeInTheDocument();
    expect(sessionStorage.getItem(CHAT_DRAFT_KEY)).toBe(
      strings.graph.askDraftPrefill('Alice Martin'),
    );
  });

  it('rend la chronologie datée groupée par document', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByTestId('graph-canvas');

    await user.click(screen.getByRole('button', { name: 'canvas:Alice Martin' }));
    await screen.findByText(strings.graph.mentionsTitle);

    await user.click(screen.getByRole('button', { name: strings.graph.actionTimeline }));

    expect(await screen.findByText(strings.graph.timelineTitle)).toBeInTheDocument();
    expect(api.getEntityTimeline).toHaveBeenCalledWith('e-alice');
    // Deux badges de source de date (source / ingestion)
    expect(screen.getByText(strings.graph.dateSourceSource)).toBeInTheDocument();
    expect(screen.getByText(strings.graph.dateSourceIngestion)).toBeInTheDocument();
    expect(screen.getByText('Lancement du projet Omniscia en janvier.')).toBeInTheDocument();
  });

  it('analyse les contradictions : paires côte à côte avec justification', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByTestId('graph-canvas');

    // Sélectionne le nœud document
    await user.click(screen.getByRole('button', { name: 'canvas:Rapport annuel 2025' }));
    await user.click(
      await screen.findByRole('button', { name: strings.graph.actionContradictions }),
    );
    await user.click(screen.getByRole('button', { name: strings.graph.contradictionsAnalyze }));

    expect(await screen.findByText(strings.graph.contradictionPassageA)).toBeInTheDocument();
    expect(screen.getByText(strings.graph.contradictionPassageB)).toBeInTheDocument();
    expect(
      screen.getByText('Les deux passages datent le lancement à des mois différents.'),
    ).toBeInTheDocument();
  });

  it('contradictions sans modèle (409 llm_required) → message configurer un modèle', async () => {
    const user = userEvent.setup();
    vi.mocked(api.getContradictions).mockRejectedValue(
      new ApiError('llm_required', 409, strings.errors.llm_required),
    );
    renderPage();
    await screen.findByTestId('graph-canvas');

    await user.click(screen.getByRole('button', { name: 'canvas:Rapport annuel 2025' }));
    await user.click(
      await screen.findByRole('button', { name: strings.graph.actionContradictions }),
    );
    await user.click(screen.getByRole('button', { name: strings.graph.contradictionsAnalyze }));

    expect(
      await screen.findByText(strings.graph.contradictionsLlmRequired),
    ).toBeInTheDocument();
  });

  it('bascule le style de rendu Constellation ↔ Obsidian et persiste le choix', async () => {
    const user = userEvent.setup();
    localStorage.removeItem('omniscia-graph-style');
    renderPage();

    // Défaut : constellation, toggle présent en vue graphe.
    const canvas = await screen.findByTestId('graph-canvas');
    expect(canvas).toHaveAttribute('data-style', 'constellation');
    const group = screen.getByRole('group', { name: strings.graph.styleToggleLabel });
    const obsidianBtn = within(group).getByRole('button', {
      name: strings.graph.styleObsidian,
    });
    expect(obsidianBtn).toHaveAttribute('aria-pressed', 'false');

    // Bascule → prop du canvas + persistance localStorage.
    await user.click(obsidianBtn);
    expect(screen.getByTestId('graph-canvas')).toHaveAttribute('data-style', 'obsidian');
    expect(obsidianBtn).toHaveAttribute('aria-pressed', 'true');
    expect(localStorage.getItem('omniscia-graph-style')).toBe('obsidian');

    // Le toggle de style disparaît en vue Liste (non pertinent).
    await user.click(screen.getByRole('button', { name: strings.graph.viewList }));
    expect(
      screen.queryByRole('group', { name: strings.graph.styleToggleLabel }),
    ).not.toBeInTheDocument();
  });

  it('bascule la couleur Type ↔ Communautés, adapte la légende et persiste', async () => {
    const user = userEvent.setup();
    localStorage.removeItem('omniscia-graph-colors');
    renderPage();

    // Défaut : couleur par type, légende des types visible.
    const canvas = await screen.findByTestId('graph-canvas');
    expect(canvas).toHaveAttribute('data-color', 'kind');
    expect(screen.getByText(strings.graph.legendEntities)).toBeInTheDocument();

    // Bascule → prop du canvas + phrase de légende communautés + persistance.
    const group = screen.getByRole('group', { name: strings.graph.colorToggleLabel });
    await user.click(
      within(group).getByRole('button', { name: strings.graph.colorByCommunity }),
    );
    expect(screen.getByTestId('graph-canvas')).toHaveAttribute('data-color', 'community');
    expect(screen.getByText(strings.graph.legendCommunities)).toBeInTheDocument();
    expect(screen.queryByText(strings.graph.legendEntities)).not.toBeInTheDocument();
    expect(localStorage.getItem('omniscia-graph-colors')).toBe('community');
    localStorage.removeItem('omniscia-graph-colors');
  });

  it('relit le style persisté au montage (obsidian)', async () => {
    localStorage.setItem('omniscia-graph-style', 'obsidian');
    renderPage();
    expect(await screen.findByTestId('graph-canvas')).toHaveAttribute(
      'data-style',
      'obsidian',
    );
    localStorage.removeItem('omniscia-graph-style');
  });

  it('affiche le bandeau de troncature quand le graphe est tronqué', async () => {
    vi.mocked(api.getGraph).mockResolvedValue(graphTruncated);
    renderPage();

    expect(
      await screen.findByText(strings.graph.truncatedBanner(graphTruncated.nodes.length)),
    ).toBeInTheDocument();
  });

  it('état vide (corpus non enrichi) → CTA admin ouvre le dialog d’extraction', async () => {
    const user = userEvent.setup();
    vi.mocked(api.getGraph).mockResolvedValue(graphEmpty);
    vi.mocked(api.extractEntities).mockResolvedValue({ jobs: [] });
    renderPage();

    expect(await screen.findByText(strings.graph.emptyTitle)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: strings.graph.extractCta }));

    const dialog = await screen.findByRole('dialog');
    await user.click(
      within(dialog).getByRole('button', { name: strings.graph.extractSubmit }),
    );

    await waitFor(() => expect(api.extractEntities).toHaveBeenCalledWith(undefined));
  });

  it('état vide côté member : pas de CTA d’extraction', async () => {
    currentUser = memberUser;
    vi.mocked(api.getGraph).mockResolvedValue(graphEmpty);
    renderPage();

    expect(await screen.findByText(strings.graph.emptyTitle)).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: strings.graph.extractCta }),
    ).not.toBeInTheDocument();
    expect(screen.getByText(strings.graph.emptyDescriptionMember)).toBeInTheDocument();
  });
});
