import { create } from 'zustand';
import { api, configureApi, setAccessToken } from '../lib/api';
import type { UserOut } from '../lib/types';

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous';

interface AuthState {
  user: UserOut | null;
  status: AuthStatus;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Restaure la session au chargement via le cookie refresh httpOnly. */
  bootstrap: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => {
  // Le client API notifie le store des refresh silencieux et des expirations.
  configureApi({
    onSessionRefreshed: (session) => {
      set({ user: session.user, status: 'authenticated' });
    },
    onSessionExpired: () => {
      setAccessToken(null);
      set({ user: null, status: 'anonymous' });
    },
  });

  return {
    user: null,
    status: 'loading',

    login: async (email, password) => {
      const session = await api.login(email.trim().toLowerCase(), password);
      setAccessToken(session.access_token);
      set({ user: session.user, status: 'authenticated' });
    },

    logout: async () => {
      try {
        await api.logout();
      } catch {
        // même en cas d'échec réseau, on termine la session côté client
      }
      setAccessToken(null);
      set({ user: null, status: 'anonymous' });
    },

    bootstrap: async () => {
      const session = await api.refresh();
      if (session) {
        set({ user: session.user, status: 'authenticated' });
      } else {
        set({ user: null, status: 'anonymous' });
      }
    },
  };
});
