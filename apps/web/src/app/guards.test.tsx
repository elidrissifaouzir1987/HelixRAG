import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it } from 'vitest';
import { useAuthStore } from '../stores/auth';
import { adminUser } from '../test/fixtures';
import { RequireAuth } from './guards';

function LoginProbe() {
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? 'aucune';
  return <div>Page de connexion — origine : {from}</div>;
}

function renderGuarded(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Routes>
        <Route path="/login" element={<LoginProbe />} />
        <Route element={<RequireAuth />}>
          <Route path="/collections" element={<div>Contenu protégé</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('RequireAuth (garde de route)', () => {
  beforeEach(() => {
    useAuthStore.setState({ user: null, status: 'anonymous' });
  });

  it('redirige un visiteur anonyme vers /login en conservant l’URL demandée', () => {
    renderGuarded('/collections');
    expect(screen.getByText(/Page de connexion/)).toBeInTheDocument();
    expect(screen.getByText(/origine : \/collections/)).toBeInTheDocument();
    expect(screen.queryByText('Contenu protégé')).not.toBeInTheDocument();
  });

  it('affiche un état de chargement pendant la restauration de session', () => {
    useAuthStore.setState({ user: null, status: 'loading' });
    renderGuarded('/collections');
    expect(screen.getByRole('status')).toBeInTheDocument();
    expect(screen.queryByText('Contenu protégé')).not.toBeInTheDocument();
  });

  it('rend le contenu protégé pour un utilisateur authentifié', () => {
    useAuthStore.setState({ user: adminUser, status: 'authenticated' });
    renderGuarded('/collections');
    expect(screen.getByText('Contenu protégé')).toBeInTheDocument();
  });
});
