import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { Spinner } from '../components/ui/Spinner';
import { strings } from '../lib/strings';
import { useAuthStore } from '../stores/auth';

function FullPageLoader() {
  return (
    <div
      role="status"
      aria-label={strings.common.loading}
      className="flex h-dvh items-center justify-center bg-canvas"
    >
      <Spinner size="lg" className="text-accent" />
    </div>
  );
}

/**
 * Garde d'authentification : session en cours de restauration → loader,
 * anonyme → /login en conservant l'URL demandée (state.from), sinon Outlet.
 */
export function RequireAuth() {
  const status = useAuthStore((state) => state.status);
  const location = useLocation();

  if (status === 'loading') return <FullPageLoader />;
  if (status === 'anonymous') {
    return (
      <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
    );
  }
  return <Outlet />;
}

/** Garde admin : les non-admins sont renvoyés vers les collections. */
export function RequireAdmin() {
  const user = useAuthStore((state) => state.user);
  if (user?.role !== 'admin') return <Navigate to="/collections" replace />;
  return <Outlet />;
}
