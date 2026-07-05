import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../lib/api';
import { strings } from '../lib/strings';
import { useAuthStore } from '../stores/auth';
import { adminUser, collectionA, collectionB, memberUser } from '../test/fixtures';
import { CollectionsPage } from './CollectionsPage';

vi.mock('../lib/api', () => ({
  api: {
    login: vi.fn(),
    logout: vi.fn(),
    refresh: vi.fn(),
    me: vi.fn(),
    listUsers: vi.fn(),
    createUser: vi.fn(),
    updateUser: vi.fn(),
    listCollections: vi.fn(),
    createCollection: vi.fn(),
    updateCollection: vi.fn(),
    deleteCollection: vi.fn(),
    listMembers: vi.fn(),
    upsertMember: vi.fn(),
    removeMember: vi.fn(),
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
      <MemoryRouter initialEntries={['/collections']}>
        <CollectionsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('CollectionsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ user: adminUser, status: 'authenticated' });
  });

  it('affiche des skeletons pendant le chargement', () => {
    vi.mocked(api.listCollections).mockReturnValue(new Promise(() => {}));
    renderPage();
    expect(screen.getAllByTestId('skeleton').length).toBeGreaterThan(0);
  });

  it('affiche la liste des collections une fois chargée', async () => {
    vi.mocked(api.listCollections).mockResolvedValue([collectionA, collectionB]);
    renderPage();

    expect(await screen.findByText('Projets internes')).toBeInTheDocument();
    expect(screen.getByText('Veille technologique')).toBeInTheDocument();
    expect(screen.getByText('3 membres')).toBeInTheDocument();
    expect(screen.queryAllByTestId('skeleton')).toHaveLength(0);
  });

  it('affiche l’empty state illustré avec CTA pour un admin', async () => {
    vi.mocked(api.listCollections).mockResolvedValue([]);
    renderPage();

    expect(await screen.findByText(strings.collections.emptyTitle)).toBeInTheDocument();
    // CTA en-tête + CTA empty state : l'action de création est bien proposée.
    expect(
      screen.getAllByRole('button', { name: new RegExp(strings.collections.newCollection) })
        .length,
    ).toBeGreaterThan(0);
  });

  it('ne rend aucune action de création pour un membre', async () => {
    useAuthStore.setState({ user: memberUser, status: 'authenticated' });
    vi.mocked(api.listCollections).mockResolvedValue([]);
    renderPage();

    expect(await screen.findByText(strings.collections.emptyTitle)).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: new RegExp(strings.collections.newCollection) }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(strings.collections.emptyDescriptionMember),
    ).toBeInTheDocument();
  });

  it('ne rend pas le menu d’actions par ligne pour un membre', async () => {
    useAuthStore.setState({ user: memberUser, status: 'authenticated' });
    vi.mocked(api.listCollections).mockResolvedValue([collectionA]);
    renderPage();

    expect(await screen.findByText('Projets internes')).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: new RegExp(strings.common.openMenu) }),
    ).not.toBeInTheDocument();
  });
});
