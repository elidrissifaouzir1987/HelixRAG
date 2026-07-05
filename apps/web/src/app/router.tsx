import { Navigate, Route, Routes } from 'react-router-dom';
import { strings } from '../lib/strings';
import { CollectionsPage } from '../pages/CollectionsPage';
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

          {/* Sections à venir (002+) : accessibles par URL directe uniquement */}
          <Route path="/chat" element={<PlaceholderPage title={strings.nav.chat} />} />
          <Route path="/library" element={<PlaceholderPage title={strings.nav.library} />} />
          <Route path="/graph" element={<PlaceholderPage title={strings.nav.graph} />} />
          <Route
            path="/connectors"
            element={<PlaceholderPage title={strings.nav.connectors} />}
          />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/collections" replace />} />
    </Routes>
  );
}
