import { Navigate, Route, Routes } from 'react-router-dom';
import { AdminPage } from '../pages/AdminPage';
import { ChatPage } from '../pages/ChatPage';
import { CollectionsPage } from '../pages/CollectionsPage';
import { ConnectorsPage } from '../pages/ConnectorsPage';
import { DocumentDetailPage } from '../pages/DocumentDetailPage';
import { GraphPage } from '../pages/GraphPage';
import { LibraryPage } from '../pages/LibraryPage';
import { LoginPage } from '../pages/LoginPage';
import { ProvidersPage } from '../pages/ProvidersPage';
import { UsersPage } from '../pages/UsersPage';
import { WebSettingsPage } from '../pages/WebSettingsPage';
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
            {/* 006-admin-packaging : tableau de bord d'administration */}
            <Route path="/admin" element={<AdminPage />} />
            <Route path="/users" element={<UsersPage />} />
            {/* US2 : réglages fournisseurs (clés cloud), admin uniquement */}
            <Route path="/settings/providers" element={<ProvidersPage />} />
            {/* 005-web-agentique : réglages recherche web, admin uniquement */}
            <Route path="/settings/web" element={<WebSettingsPage />} />
          </Route>

          {/* 002-ingestion : Bibliothèque + Connecteurs */}
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/library/:id" element={<DocumentDetailPage />} />
          <Route path="/connectors" element={<ConnectorsPage />} />

          {/* 004-graphe : écran Graphe de connaissances */}
          <Route path="/graph" element={<GraphPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/chat" replace />} />
    </Routes>
  );
}
