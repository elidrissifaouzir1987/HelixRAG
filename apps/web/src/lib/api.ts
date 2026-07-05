import { ApiError, messageForCode } from './errors';
import { strings } from './strings';
import type { CollectionOut, MemberOut, Role, SessionOut, UserOut } from './types';

/**
 * Client REST typé pour /api/v1 (contrats 001-socle).
 *
 * - Access token gardé EN MÉMOIRE uniquement (jamais localStorage).
 * - Cookie refresh httpOnly géré par le serveur → credentials: 'include'.
 * - Sur 401 : UNE tentative de refresh mutualisée (les requêtes concurrentes
 *   attendent la même promesse), puis rejeu de la requête ; sinon déconnexion.
 * - Enveloppe d'erreur {"error": {"code", "message"}} (R8) → ApiError avec
 *   message français mappé par code.
 */

const BASE_URL = '/api/v1';

let accessToken: string | null = null;
let refreshPromise: Promise<SessionOut | null> | null = null;

interface ApiHandlers {
  /** Appelé quand un refresh silencieux réussit (nouveau token + user). */
  onSessionRefreshed?: (session: SessionOut) => void;
  /** Appelé quand la session est définitivement expirée/révoquée. */
  onSessionExpired?: () => void;
}

let handlers: ApiHandlers = {};

export function configureApi(next: ApiHandlers): void {
  handlers = { ...handlers, ...next };
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

async function toApiError(response: Response): Promise<ApiError> {
  let code = 'unknown';
  let serverMessage: string | undefined;
  try {
    const body: unknown = await response.clone().json();
    if (body && typeof body === 'object' && 'error' in body) {
      const err = (body as { error?: { code?: unknown; message?: unknown } }).error;
      if (err && typeof err.code === 'string') code = err.code;
      if (err && typeof err.message === 'string') serverMessage = err.message;
    }
  } catch {
    // corps non JSON : on garde le code générique
  }
  return new ApiError(code, response.status, messageForCode(code, serverMessage));
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  /** true pour les routes d'auth : un 401 ne doit pas déclencher de refresh. */
  skipRefresh?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, skipRefresh = false } = options;

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      credentials: 'include',
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError('network', 0, strings.errors.network);
  }

  if (response.status === 401 && !skipRefresh) {
    const session = await refreshSession();
    if (session) {
      return request<T>(path, { ...options, skipRefresh: true });
    }
    handlers.onSessionExpired?.();
    throw await toApiError(response);
  }

  if (!response.ok) {
    throw await toApiError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

/**
 * Rafraîchit la session via le cookie httpOnly. Mutualisé : tous les appels
 * concurrents partagent la même promesse. Retourne null si la session est morte.
 */
export function refreshSession(): Promise<SessionOut | null> {
  refreshPromise ??= (async () => {
    try {
      const response = await fetch(`${BASE_URL}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
      });
      if (!response.ok) return null;
      const session = (await response.json()) as SessionOut;
      accessToken = session.access_token;
      handlers.onSessionRefreshed?.(session);
      return session;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<SessionOut>('/auth/login', {
      method: 'POST',
      body: { email, password },
      skipRefresh: true,
    }),
  refresh: (): Promise<SessionOut | null> => refreshSession(),
  logout: () => request<void>('/auth/logout', { method: 'POST', skipRefresh: true }),
  me: () => request<UserOut>('/auth/me'),

  // Users (admin)
  listUsers: () => request<UserOut[]>('/users'),
  createUser: (input: { email: string; password: string; display_name?: string; role?: Role }) =>
    request<UserOut>('/users', { method: 'POST', body: input }),
  updateUser: (
    id: string,
    input: { display_name?: string; role?: Role; is_active?: boolean; password?: string },
  ) => request<UserOut>(`/users/${id}`, { method: 'PATCH', body: input }),

  // Collections
  listCollections: () => request<CollectionOut[]>('/collections'),
  createCollection: (input: { name: string; description?: string }) =>
    request<CollectionOut>('/collections', { method: 'POST', body: input }),
  updateCollection: (id: string, input: { name?: string; description?: string }) =>
    request<CollectionOut>(`/collections/${id}`, { method: 'PATCH', body: input }),
  deleteCollection: (id: string) => request<void>(`/collections/${id}`, { method: 'DELETE' }),
  listMembers: (id: string) => request<MemberOut[]>(`/collections/${id}/members`),
  upsertMember: (collectionId: string, userId: string, collectionRole?: string) =>
    request<void>(`/collections/${collectionId}/members/${userId}`, {
      method: 'PUT',
      body: { collection_role: collectionRole ?? null },
    }),
  removeMember: (collectionId: string, userId: string) =>
    request<void>(`/collections/${collectionId}/members/${userId}`, { method: 'DELETE' }),
};
