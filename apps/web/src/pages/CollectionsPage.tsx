import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import type { FormEvent } from 'react';
import { DotsIcon, FolderIcon, PlusIcon, XIcon } from '../components/icons';
import { PageHeader } from '../components/PageHeader';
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
import { Spinner } from '../components/ui/Spinner';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { errorMessage } from '../lib/errors';
import { formatDate } from '../lib/format';
import { strings } from '../lib/strings';
import type { CollectionOut } from '../lib/types';
import { useAuthStore } from '../stores/auth';

const t = strings.collections;

/* ------------------------------------------------------------------ */
/* Dialog création / édition                                           */
/* ------------------------------------------------------------------ */

interface CollectionFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  submitLabel: string;
  pending: boolean;
  initial?: CollectionOut | null;
  onSubmit: (values: { name: string; description: string }) => void;
}

function CollectionFormDialog({
  open,
  onOpenChange,
  title,
  description,
  submitLabel,
  pending,
  initial,
  onSubmit,
}: CollectionFormDialogProps) {
  const [name, setName] = useState(initial?.name ?? '');
  const [desc, setDesc] = useState(initial?.description ?? '');

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (pending || !name.trim()) return;
    onSubmit({ name: name.trim(), description: desc.trim() });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription>{description}</DialogDescription>
        <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
          <Field label={t.nameLabel}>
            <Input
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
              autoFocus
            />
          </Field>
          <Field label={`${t.descriptionLabel} (${strings.common.optional})`}>
            <Input value={desc} onChange={(event) => setDesc(event.target.value)} />
          </Field>
          <DialogFooter>
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              {strings.common.cancel}
            </Button>
            <Button type="submit" loading={pending} disabled={!name.trim()}>
              {submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ */
/* Dialog membres                                                      */
/* ------------------------------------------------------------------ */

function MembersDialog({
  collection,
  onClose,
}: {
  collection: CollectionOut;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [selectedUserId, setSelectedUserId] = useState('');

  const membersQuery = useQuery({
    queryKey: ['collections', collection.id, 'members'],
    queryFn: () => api.listMembers(collection.id),
  });
  const usersQuery = useQuery({ queryKey: ['users'], queryFn: () => api.listUsers() });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['collections', collection.id, 'members'] });
    void queryClient.invalidateQueries({ queryKey: ['collections'], exact: true });
  };

  const addMutation = useMutation({
    mutationFn: (userId: string) => api.upsertMember(collection.id, userId),
    onSuccess: () => {
      invalidate();
      setSelectedUserId('');
      toast({ title: t.memberAdded, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const removeMutation = useMutation({
    mutationFn: (userId: string) => api.removeMember(collection.id, userId),
    onSuccess: () => {
      invalidate();
      toast({ title: t.memberRemoved, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const members = membersQuery.data ?? [];
  const candidates = (usersQuery.data ?? []).filter(
    (user) => user.is_active && !members.some((member) => member.user.id === user.id),
  );

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogTitle>{t.membersTitle(collection.name)}</DialogTitle>
        <DialogDescription>{t.membersDescription}</DialogDescription>

        <div className="mt-5 flex flex-col gap-4">
          {membersQuery.isPending ? (
            <div className="flex justify-center py-6" role="status" aria-label={strings.common.loading}>
              <Spinner className="text-accent" />
            </div>
          ) : members.length === 0 ? (
            <p className="py-2 text-base text-text-secondary">{t.noMembers}</p>
          ) : (
            <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto">
              {members.map(({ user }) => (
                <li
                  key={user.id}
                  className="flex items-center gap-3 rounded-sm px-2 py-1.5 transition-colors duration-150 hover:bg-surface-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-base font-medium text-text-primary">
                      {user.display_name || user.email}
                    </p>
                    <p className="truncate text-sm text-text-muted">{user.email}</p>
                  </div>
                  <button
                    type="button"
                    aria-label={t.removeMember(user.email)}
                    onClick={() => removeMutation.mutate(user.id)}
                    disabled={removeMutation.isPending}
                    className="inline-flex size-7 shrink-0 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-danger-soft hover:text-danger disabled:opacity-55"
                  >
                    <XIcon size={14} />
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="flex items-end gap-2 border-t border-border pt-4">
            <Field label={t.selectUserLabel} className="flex-1">
              <Select
                value={selectedUserId}
                onChange={(event) => setSelectedUserId(event.target.value)}
              >
                <option value="">{t.selectUser}</option>
                {candidates.map((user) => (
                  <option key={user.id} value={user.id}>
                    {user.display_name ? `${user.display_name} — ${user.email}` : user.email}
                  </option>
                ))}
              </Select>
            </Field>
            <Button
              onClick={() => selectedUserId && addMutation.mutate(selectedUserId)}
              disabled={!selectedUserId}
              loading={addMutation.isPending}
            >
              {strings.common.add}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

export function CollectionsPage() {
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === 'admin';
  const queryClient = useQueryClient();

  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
  });

  const [createOpen, setCreateOpen] = useState(false);
  const [renameTarget, setRenameTarget] = useState<CollectionOut | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<CollectionOut | null>(null);
  const [membersTarget, setMembersTarget] = useState<CollectionOut | null>(null);

  const invalidateCollections = () =>
    void queryClient.invalidateQueries({ queryKey: ['collections'], exact: true });

  const createMutation = useMutation({
    mutationFn: (values: { name: string; description: string }) =>
      api.createCollection({ name: values.name, description: values.description || undefined }),
    onSuccess: () => {
      invalidateCollections();
      setCreateOpen(false);
      toast({ title: t.created, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, values }: { id: string; values: { name: string; description: string } }) =>
      api.updateCollection(id, { name: values.name, description: values.description }),
    onSuccess: () => {
      invalidateCollections();
      setRenameTarget(null);
      toast({ title: t.updated, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteCollection(id),
    onSuccess: () => {
      invalidateCollections();
      setDeleteTarget(null);
      toast({ title: t.deleted, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const collections = collectionsQuery.data ?? [];

  return (
    <>
      <PageHeader
        title={t.title}
        description={t.description}
        actions={
          isAdmin ? (
            <Button onClick={() => setCreateOpen(true)}>
              <PlusIcon size={14} />
              {t.newCollection}
            </Button>
          ) : undefined
        }
      />

      {collectionsQuery.isPending ? (
        <div
          role="status"
          aria-label={strings.common.loading}
          className="flex flex-col gap-px overflow-hidden rounded-lg border border-border bg-surface-1"
        >
          {[0, 1, 2].map((index) => (
            <div key={index} className="flex items-center gap-4 px-5 py-4">
              <Skeleton className="size-9 rounded-md" />
              <div className="flex flex-1 flex-col gap-2">
                <Skeleton className="h-4 w-48" />
                <Skeleton className="h-3 w-72" />
              </div>
              <Skeleton className="h-3 w-20" />
            </div>
          ))}
        </div>
      ) : collectionsQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="text-base text-danger">{t.loadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void collectionsQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : collections.length === 0 ? (
        <EmptyState
          title={t.emptyTitle}
          description={isAdmin ? t.emptyDescriptionAdmin : t.emptyDescriptionMember}
          action={
            isAdmin ? (
              <Button onClick={() => setCreateOpen(true)}>
                <PlusIcon size={14} />
                {t.newCollection}
              </Button>
            ) : undefined
          }
        />
      ) : (
        <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
          {collections.map((collection) => (
            <li key={collection.id} className="flex items-center gap-4 px-5 py-4">
              <div
                aria-hidden="true"
                className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent"
              >
                <FolderIcon />
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-base font-medium text-text-primary">
                  {collection.name}
                </p>
                <p className="truncate text-sm text-text-secondary">
                  {collection.description || t.noDescription}
                </p>
              </div>
              <div className="hidden shrink-0 flex-col items-end gap-0.5 sm:flex">
                <span className="text-sm text-text-secondary">
                  {t.memberCount(collection.member_count)}
                </span>
                <span className="text-xs text-text-muted">
                  {t.createdOn(formatDate(collection.created_at))}
                </span>
              </div>
              {isAdmin && (
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <button
                      type="button"
                      aria-label={`${strings.common.openMenu} — ${collection.name}`}
                      className="inline-flex size-8 shrink-0 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-text-primary"
                    >
                      <DotsIcon />
                    </button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent>
                    <DropdownMenuItem onSelect={() => setRenameTarget(collection)}>
                      {t.rename}
                    </DropdownMenuItem>
                    <DropdownMenuItem onSelect={() => setMembersTarget(collection)}>
                      {t.manageMembers}
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem danger onSelect={() => setDeleteTarget(collection)}>
                      {strings.common.delete}
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              )}
            </li>
          ))}
        </ul>
      )}

      {/* Création (admin) */}
      {isAdmin && createOpen && (
        <CollectionFormDialog
          open
          onOpenChange={(open) => !open && setCreateOpen(false)}
          title={t.createTitle}
          description={t.createDescription}
          submitLabel={strings.common.create}
          pending={createMutation.isPending}
          onSubmit={(values) => createMutation.mutate(values)}
        />
      )}

      {/* Renommage (admin) */}
      {isAdmin && renameTarget && (
        <CollectionFormDialog
          open
          onOpenChange={(open) => !open && setRenameTarget(null)}
          title={t.renameTitle}
          description={t.renameDescription}
          submitLabel={strings.common.save}
          pending={updateMutation.isPending}
          initial={renameTarget}
          onSubmit={(values) => updateMutation.mutate({ id: renameTarget.id, values })}
        />
      )}

      {/* Suppression (admin) */}
      {isAdmin && deleteTarget && (
        <Dialog open onOpenChange={(open) => !open && setDeleteTarget(null)}>
          <DialogContent>
            <DialogTitle>{t.deleteTitle}</DialogTitle>
            <DialogDescription>{t.deleteConfirm(deleteTarget.name)}</DialogDescription>
            <DialogFooter>
              <Button variant="ghost" onClick={() => setDeleteTarget(null)}>
                {strings.common.cancel}
              </Button>
              <Button
                variant="danger"
                loading={deleteMutation.isPending}
                onClick={() => deleteMutation.mutate(deleteTarget.id)}
              >
                {strings.common.delete}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      {/* Membres (admin) */}
      {isAdmin && membersTarget && (
        <MembersDialog collection={membersTarget} onClose={() => setMembersTarget(null)} />
      )}
    </>
  );
}
