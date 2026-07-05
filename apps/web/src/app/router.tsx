import { Navigate, Route, Routes } from 'react-router-dom';
import { strings } from '../lib/strings';
import { CollectionsPage } from '../pages/CollectionsPage';
import { ConnectorsPage } from '../pages/ConnectorsPage';
import { DocumentDetailPage } from '../pages/DocumentDetailPage';
import { LibraryPage } from '../pages/LibraryPage';
import { LoginPage } from '../pages/LoginPage';
import { PlaceholderPage } from '../pages/PlaceholderPage';
import { UsersPage } from '../pages/UsersPage';
import { AppShell } from './AppShell';
import { RequireAdmin, RequireAuth } from './guards';

/** Table des routes : /login public, tout le reste derrière la garde d'auth. */
export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/collections" replace />} />
          <Route path="/collections" element={<CollectionsPage />} />

          <Route element={<RequireAdmin />}>
            <Route path="/users" element={<UsersPage />} />
          </Route>

          {/* 002-ingestion : Bibliothèque + Connecteurs */}
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/library/:id" element={<DocumentDetailPage />} />
          <Route path="/connectors" element={<ConnectorsPage />} />

          {/* Sections à venir (003+) : accessibles par URL directe uniquement */}
          <Route path="/chat" element={<PlaceholderPage title={strings.nav.chat} />} />
          <Route path="/graph" element={<PlaceholderPage title={strings.nav.graph} />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/collections" replace />} />
    </Routes>
  );
}
