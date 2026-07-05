import { useEffect, useState } from 'react';
import { FolderIcon } from '../../components/icons';
import { Button } from '../../components/ui/Button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from '../../components/ui/Dialog';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { CollectionOut } from '../../lib/types';

const t = strings.chat;

/**
 * Contrôle de périmètre (scope) affiché dans l'en-tête d'une conversation.
 * Bouton résumé (« toutes mes collections » / « N collections ») → dialog de
 * multi-sélection des collections de l'utilisateur → PATCH scope_collection_ids.
 *
 * Le scope stocké peut référencer une collection supprimée (obsolète) : on la
 * signale discrètement (`stale`) sans casser l'affichage.
 */
export function ScopeControl({
  collections,
  scopeIds,
  disabled,
  onApply,
}: {
  collections: CollectionOut[];
  scopeIds: string[];
  disabled?: boolean;
  onApply: (ids: string[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set(scopeIds));

  // Ré-aligne la sélection locale sur le scope courant à chaque ouverture.
  useEffect(() => {
    if (open) setSelected(new Set(scopeIds));
  }, [open, scopeIds]);

  const knownIds = new Set(collections.map((c) => c.id));
  // Un id du scope qui n'existe plus dans les collections de l'utilisateur = obsolète.
  const stale = scopeIds.some((id) => !knownIds.has(id));
  const count = scopeIds.length;

  const summary = count === 0 ? t.scopeButtonAll : t.scopeButtonSome(count);

  const toggle = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleApply = () => {
    // On conserve uniquement des ids de collections encore existantes : appliquer le
    // périmètre nettoie donc un éventuel scope obsolète.
    onApply([...selected].filter((id) => knownIds.has(id)));
    setOpen(false);
  };

  return (
    <>
      <button
        type="button"
        aria-label={t.scopeLabel}
        disabled={disabled}
        onClick={() => setOpen(true)}
        className={cn(
          'inline-flex h-8 max-w-56 items-center gap-1.5 rounded-sm border border-border bg-surface-1 px-2.5 text-sm',
          'transition-colors duration-150 hover:border-border-strong',
          'disabled:cursor-not-allowed disabled:opacity-55',
          stale ? 'text-warning' : 'text-text-secondary',
        )}
      >
        <FolderIcon size={14} className="shrink-0" />
        <span className="truncate">{summary}</span>
        {stale && (
          <span
            aria-hidden="true"
            className="size-1.5 shrink-0 rounded-full bg-warning"
            title={t.scopeStale}
          />
        )}
      </button>

      {open && (
        <Dialog open onOpenChange={setOpen}>
          <DialogContent>
            <DialogTitle>{t.scopeDialogTitle}</DialogTitle>
            <DialogDescription>{t.scopeDialogDescription}</DialogDescription>

            {stale && (
              <p className="mt-3 rounded-sm bg-warning-soft px-3 py-2 text-sm text-warning">
                {t.scopeStale}
              </p>
            )}

            <div className="mt-4 flex max-h-64 flex-col gap-1 overflow-y-auto">
              {collections.length === 0 ? (
                <p className="py-6 text-center text-sm text-text-muted">{t.scopeNoCollections}</p>
              ) : (
                collections.map((collection) => {
                  const checked = selected.has(collection.id);
                  return (
                    <label
                      key={collection.id}
                      className={cn(
                        'flex cursor-pointer items-center gap-3 rounded-sm px-3 py-2 text-base',
                        'transition-colors duration-150 hover:bg-surface-2',
                      )}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggle(collection.id)}
                        className="size-4 shrink-0 accent-[var(--color-accent)]"
                      />
                      <span className="min-w-0 flex-1 truncate text-text-primary">
                        {collection.name}
                      </span>
                    </label>
                  );
                })
              )}
            </div>

            <p className="mt-3 text-sm text-text-muted">{t.scopeAllOption} : décochez tout.</p>

            <DialogFooter>
              <Button variant="ghost" onClick={() => setOpen(false)}>
                {strings.common.cancel}
              </Button>
              <Button onClick={handleApply}>{t.scopeSave}</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
