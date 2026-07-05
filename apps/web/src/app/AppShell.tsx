import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { ComponentType } from 'react';
import { Monogram } from '../components/Monogram';
import {
  ChatIcon,
  ChevronsUpDownIcon,
  FolderIcon,
  GlobeIcon,
  GraphIcon,
  LibraryIcon,
  PlugIcon,
  SettingsIcon,
  UsersIcon,
} from '../components/icons';
import { Badge } from '../components/ui/Badge';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '../components/ui/DropdownMenu';
import { ThemeToggle } from '../components/ui/ThemeToggle';
import { cn } from '../lib/cn';
import { strings } from '../lib/strings';
import type { UserOut } from '../lib/types';
import { useAuthStore } from '../stores/auth';

interface NavEntry {
  label: string;
  icon: ComponentType<{ size?: number; className?: string }>;
  to: string;
}

const sectionItems: NavEntry[] = [
  { label: strings.nav.chat, icon: ChatIcon, to: '/chat' },
  { label: strings.nav.library, icon: LibraryIcon, to: '/library' },
  { label: strings.nav.graph, icon: GraphIcon, to: '/graph' },
  { label: strings.nav.connectors, icon: PlugIcon, to: '/connectors' },
  { label: strings.nav.collections, icon: FolderIcon, to: '/collections' },
];

const navItemBase =
  'flex h-9 items-center gap-3 rounded-sm px-3 text-base font-medium transition-colors duration-150';

function initialsOf(user: UserOut): string {
  const source = user.display_name?.trim() || user.email;
  const words = source.split(/[\s._@-]+/).filter(Boolean);
  const letters = words.slice(0, 2).map((word) => word[0] ?? '');
  return letters.join('').toUpperCase() || '?';
}

function UserMenu({ user }: { user: UserOut }) {
  const logout = useAuthStore((state) => state.logout);
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className={cn(
            'flex min-w-0 flex-1 items-center gap-2.5 rounded-sm p-1.5 text-left',
            'transition-colors duration-150 hover:bg-surface-2',
          )}
        >
          <span
            aria-hidden="true"
            className="flex size-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent"
          >
            {initialsOf(user)}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-text-primary">
              {user.display_name || user.email}
            </span>
            <span className="block truncate text-xs text-text-muted">
              {strings.roles[user.role]}
            </span>
          </span>
          <ChevronsUpDownIcon size={14} className="shrink-0 text-text-muted" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent side="top" align="start" className="w-56">
        <div className="px-2.5 py-2">
          <p className="truncate text-sm font-medium text-text-primary">
            {user.display_name || user.email}
          </p>
          <p className="truncate text-xs text-text-muted">{user.email}</p>
          <Badge tone={user.role === 'admin' ? 'accent' : 'neutral'} className="mt-2">
            {strings.roles[user.role]}
          </Badge>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void handleLogout()}>
          {strings.auth.logout}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Shell applicatif : sidebar de navigation + zone principale. */
export function AppShell() {
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === 'admin';
  // Le Chat et le Graphe occupent toute la surface (mises en page dédiées) ; les
  // autres pages gardent le conteneur centré et l'espacement de lecture confortable.
  const pathname = useLocation().pathname;
  const isFullBleed = pathname.startsWith('/chat') || pathname.startsWith('/graph');

  return (
    <div className="flex h-dvh bg-canvas text-text-primary">
      <aside
        aria-label={strings.nav.main}
        className="flex w-60 shrink-0 flex-col border-r border-border"
      >
        <div className="flex items-center gap-2.5 px-4 pb-4 pt-5">
          <Monogram />
          <span className="text-lg font-semibold tracking-tight">{strings.app.name}</span>
        </div>

        <nav aria-label={strings.nav.sections} className="flex-1 overflow-y-auto px-2 py-2">
          <ul className="flex flex-col gap-0.5">
            {sectionItems.map(({ label, icon: Icon, to }) => (
              <li key={label}>
                <NavLink
                  to={to}
                  className={({ isActive }) =>
                    cn(
                      navItemBase,
                      isActive
                        ? 'bg-accent-soft text-accent'
                        : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                    )
                  }
                >
                  <Icon className="shrink-0" />
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>

          {isAdmin && (
            <>
              <p className="mb-1 mt-6 px-3 text-xs font-medium uppercase tracking-wider text-text-muted">
                {strings.nav.admin}
              </p>
              <ul className="flex flex-col gap-0.5">
                <li>
                  <NavLink
                    to="/users"
                    className={({ isActive }) =>
                      cn(
                        navItemBase,
                        isActive
                          ? 'bg-accent-soft text-accent'
                          : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                      )
                    }
                  >
                    <UsersIcon className="shrink-0" />
                    {strings.nav.users}
                  </NavLink>
                </li>
                <li>
                  <NavLink
                    to="/settings/providers"
                    className={({ isActive }) =>
                      cn(
                        navItemBase,
                        isActive
                          ? 'bg-accent-soft text-accent'
                          : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                      )
                    }
                  >
                    <SettingsIcon className="shrink-0" />
                    {strings.nav.settings}
                  </NavLink>
                </li>
                <li>
                  <NavLink
                    to="/settings/web"
                    className={({ isActive }) =>
                      cn(
                        navItemBase,
                        isActive
                          ? 'bg-accent-soft text-accent'
                          : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                      )
                    }
                  >
                    <GlobeIcon className="shrink-0" />
                    {strings.nav.webSettings}
                  </NavLink>
                </li>
              </ul>
            </>
          )}
        </nav>

        <div className="flex items-center gap-1 border-t border-border p-3">
          {user && <UserMenu user={user} />}
          <ThemeToggle />
        </div>
      </aside>

      {isFullBleed ? (
        <main className="flex min-w-0 flex-1 overflow-hidden">
          <Outlet />
        </main>
      ) : (
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-4xl px-8 py-10">
            <Outlet />
          </div>
        </main>
      )}
    </div>
  );
}
