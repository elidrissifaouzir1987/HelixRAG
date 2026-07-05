import { Navigate, Route, Routes } from 'react-router-dom';
import { strings } from '../lib/strings';
import { ChatPage } from '../pages/ChatPage';
import { CollectionsPage } from '../pages/CollectionsPage';
import { ConnectorsPage } from '../pages/ConnectorsPage';
import { DocumentDetailPage } from '../pages/DocumentDetailPage';
import { LibraryPage } from '../pages/LibraryPage';
import { LoginPage } from '../pages/LoginPage';
import { PlaceholderPage } from '../pages/PlaceholderPage';
import { ProvidersPage } from '../pages/ProvidersPage';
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
          {/* 003-retrieval-chat : le Chat est l'accueil de l'app connectée. */}
          <Route index element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/chat/:conversationId" element={<ChatPage />} />

          <Route path="/collections" element={<CollectionsPage />} />

          <Route element={<RequireAdmin />}>
            <Route path="/users" element={<UsersPage />} />
            {/* US2 : réglages fournisseurs (clés cloud), admin uniquement */}
            <Route path="/settings/providers" element={<ProvidersPage />} />
          </Route>

          {/* 002-ingestion : Bibliothèque + Connecteurs */}
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/library/:id" element={<DocumentDetailPage />} />
          <Route path="/connectors" element={<ConnectorsPage />} />

          {/* Sections à venir (004+) : accessibles par URL directe uniquement */}
          <Route path="/graph" element={<PlaceholderPage title={strings.nav.graph} />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/chat" replace />} />
    </Routes>
  );
}
