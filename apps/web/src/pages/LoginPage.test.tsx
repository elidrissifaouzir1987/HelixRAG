import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../lib/api';
import { ApiError } from '../lib/errors';
import { strings } from '../lib/strings';
import { useAuthStore } from '../stores/auth';
import { adminUser } from '../test/fixtures';
import { LoginPage } from './LoginPage';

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

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={['/login']}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/collections" element={<div>Espace collections</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('LoginPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ user: null, status: 'anonymous' });
  });

  it('affiche le formulaire de connexion accessible', () => {
    renderLogin();
    expect(screen.getByRole('heading', { name: 'Omniscia' })).toBeInTheDocument();
    expect(screen.getByLabelText(strings.auth.email)).toBeInTheDocument();
    expect(screen.getByLabelText(strings.auth.password)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: strings.auth.submit })).toBeInTheDocument();
  });

  it('soumet les identifiants, appelle l’API et redirige après succès', async () => {
    const user = userEvent.setup();
    vi.mocked(api.login).mockResolvedValue({ access_token: 'jwt-test', user: adminUser });

    renderLogin();
    await user.type(screen.getByLabelText(strings.auth.email), 'Admin@Omniscia.test');
    await user.type(screen.getByLabelText(strings.auth.password), 'motdepasse');
    await user.click(screen.getByRole('button', { name: strings.auth.submit }));

    // Le store normalise l'email (trim + minuscules) avant l'appel API.
    expect(api.login).toHaveBeenCalledTimes(1);
    expect(api.login).toHaveBeenCalledWith('admin@omniscia.test', 'motdepasse');
    expect(await screen.findByText('Espace collections')).toBeInTheDocument();
  });

  it('affiche « Identifiants invalides » sur erreur invalid_credentials', async () => {
    const user = userEvent.setup();
    vi.mocked(api.login).mockRejectedValue(
      new ApiError('invalid_credentials', 401, strings.errors.invalid_credentials),
    );

    renderLogin();
    await user.type(screen.getByLabelText(strings.auth.email), 'admin@omniscia.test');
    await user.type(screen.getByLabelText(strings.auth.password), 'mauvais');
    await user.click(screen.getByRole('button', { name: strings.auth.submit }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Identifiants invalides');
    // Pas de redirection : on reste sur le formulaire.
    expect(screen.getByRole('button', { name: strings.auth.submit })).toBeInTheDocument();
  });
});
