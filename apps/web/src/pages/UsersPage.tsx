import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import type { FormEvent } from 'react';
import { DotsIcon, PlusIcon } from '../components/icons';
import { PageHeader } from '../components/PageHeader';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from '../components/ui/Dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '../components/ui/DropdownMenu';
import { EmptyState } from '../components/ui/EmptyState';
import { Field } from '../components/ui/Field';
import { Input } from '../components/ui/Input';
import { Select } from '../components/ui/Select';
import { Skeleton } from '../components/ui/Skeleton';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { errorMessage } from '../lib/errors';
import { strings } from '../lib/strings';
import type { Role, UserOut } from '../lib/types';

const t = strings.users;
const ROLES: Role[] = ['admin', 'member', 'viewer'];

function CreateUserDialog({
  open,
  onOpenChange,
  pending,
  onSubmit,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  pending: boolean;
  onSubmit: (values: { email: string; password: string; display_name?: string; role: Role }) => void;
}) {
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<Role>('member');

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (pending || !email.trim() || !password) return;
    onSubmit({
      email: email.trim(),
      password,
      display_name: displayName.trim() || undefined,
      role,
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogTitle>{t.createTitle}</DialogTitle>
        <DialogDescription>{t.createDescription}</DialogDescription>
        <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
          <Field label={t.emailLabel}>
            <Input
              type="email"
              autoComplete="off"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoFocus
            />
          </Field>
          <Field label={`${t.nameLabel} (${strings.common.optional})`}>
            <Input value={displayName} onChange={(event) => setDisplayName(event.target.value)} />
          </Field>
          <Field label={t.passwordLabel}>
            <Input
              type="password"
              autoComplete="new-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>
          <Field label={t.roleLabel}>
            <Select value={role} onChange={(event) => setRole(event.target.value as Role)}>
              {ROLES.map((value) => (
                <option key={value} value={value}>
                  {strings.roles[value]}
                </option>
              ))}
            </Select>
          </Field>
          <DialogFooter>
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              {strings.common.cancel}
            </Button>
            <Button type="submit" loading={pending} disabled={!email.trim() || !password}>
              {strings.common.create}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Administration des utilisateurs (admin uniquement — garde routeur en amont). */
export function UsersPage() {
  const queryClient = useQueryClient();
  const usersQuery = useQuery({ queryKey: ['users'], queryFn: () => api.listUsers() });
  const [createOpen, setCreateOpen] = useState(false);

  const invalidateUsers = () => void queryClient.invalidateQueries({ queryKey: ['users'] });

  const createMutation = useMutation({
    mutationFn: (values: { email: string; password: string; display_name?: string; role: Role }) =>
      api.createUser(values),
    onSuccess: () => {
      invalidateUsers();
      setCreateOpen(false);
      toast({ title: t.created, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, input }: { id: string; input: Parameters<typeof api.updateUser>[1] }) =>
      api.updateUser(id, input),
    onSuccess: () => {
      invalidateUsers();
      toast({ title: t.updated, variant: 'success' });
    },
    // last_admin (409) arrive ici → toast avec le message français mappé
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const users = usersQuery.data ?? [];

  return (
    <>
      <PageHeader
        title={t.title}
        description={t.description}
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <PlusIcon size={14} />
            {t.newUser}
          </Button>
        }
      />

      {usersQuery.isPending ? (
        <div
          role="status"
          aria-label={strings.common.loading}
          className="flex flex-col gap-px overflow-hidden rounded-lg border border-border bg-surface-1"
        >
          {[0, 1, 2].map((index) => (
            <div key={index} className="flex items-center gap-4 px-5 py-4">
              <div className="flex flex-1 flex-col gap-2">
                <Skeleton className="h-4 w-56" />
                <Skeleton className="h-3 w-32" />
              </div>
              <Skeleton className="h-5 w-24 rounded-full" />
            </div>
          ))}
        </div>
      ) : usersQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="text-base text-danger">{t.loadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void usersQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : users.length === 0 ? (
        <EmptyState title={t.emptyTitle} />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface-1">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className="px-5 py-3 text-sm font-medium text-text-secondary">
                  {t.colEmail}
                </th>
                <th scope="col" className="px-5 py-3 text-sm font-medium text-text-secondary">
                  {t.colName}
                </th>
                <th scope="col" className="px-5 py-3 text-sm font-medium text-text-secondary">
                  {t.colRole}
                </th>
                <th scope="col" className="px-5 py-3 text-sm font-medium text-text-secondary">
                  {t.colStatus}
                </th>
                <th scope="col" className="px-5 py-3">
                  <span className="sr-only">{t.colActions}</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {users.map((user: UserOut) => (
                <tr key={user.id}>
                  <td className="px-5 py-3.5 text-base font-medium text-text-primary">
                    {user.email}
                  </td>
                  <td className="px-5 py-3.5 text-base text-text-secondary">
                    {user.display_name || '—'}
                  </td>
                  <td className="px-5 py-3.5">
                    <Badge tone={user.role === 'admin' ? 'accent' : 'neutral'}>
                      {strings.roles[user.role]}
                    </Badge>
                  </td>
                  <td className="px-5 py-3.5">
                    <Badge tone={user.is_active ? 'success' : 'neutral'}>
                      {user.is_active ? t.active : t.inactive}
                    </Badge>
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <button
                          type="button"
                          aria-label={`${strings.common.openMenu} — ${user.email}`}
                          className="inline-flex size-8 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-text-primary"
                        >
                          <DotsIcon />
                        </button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent>
                        {ROLES.filter((role) => role !== user.role).map((role) => (
                          <DropdownMenuItem
                            key={role}
                            onSelect={() =>
                              updateMutation.mutate({ id: user.id, input: { role } })
                            }
                          >
                            {t.roleItem(strings.roles[role])}
                          </DropdownMenuItem>
                        ))}
                        <DropdownMenuSeparator />
                        {user.is_active ? (
                          <DropdownMenuItem
                            danger
                            onSelect={() =>
                              updateMutation.mutate({ id: user.id, input: { is_active: false } })
                            }
                          >
                            {t.deactivate}
                          </DropdownMenuItem>
                        ) : (
                          <DropdownMenuItem
                            onSelect={() =>
                              updateMutation.mutate({ id: user.id, input: { is_active: true } })
                            }
                          >
                            {t.reactivate}
                          </DropdownMenuItem>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {createOpen && (
        <CreateUserDialog
          open
          onOpenChange={(open) => !open && setCreateOpen(false)}
          pending={createMutation.isPending}
          onSubmit={(values) => createMutation.mutate(values)}
        />
      )}
    </>
  );
}
