import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import type { FormEvent } from 'react';
import { Button } from '../../components/ui/Button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from '../../components/ui/Dialog';
import { Field } from '../../components/ui/Field';
import { Select } from '../../components/ui/Select';
import { toast } from '../../components/ui/Toaster';
import { api } from '../../lib/api';
import { errorMessage } from '../../lib/errors';
import { strings } from '../../lib/strings';

const t = strings.graph;

/**
 * Extraction rétroactive d'entités (US4, admin). Choix du périmètre (une collection
 * ou tout le corpus) → POST /graph/extract → toast + les travaux rejoignent la file
 * d'ingestion (lien vers /connectors). Idempotent côté serveur.
 */
export function ExtractDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [collectionId, setCollectionId] = useState('');

  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
    enabled: open,
  });

  const mutation = useMutation({
    mutationFn: (scope: string) => api.extractEntities(scope || undefined),
    onSuccess: (result) => {
      toast({ title: t.extractStarted(result.jobs.length), variant: 'success' });
      onOpenChange(false);
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (mutation.isPending) return;
    mutation.mutate(collectionId);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogTitle>{t.extractTitle}</DialogTitle>
        <DialogDescription>{t.extractDescription}</DialogDescription>

        <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
          <Field label={t.extractScopeLabel}>
            <Select
              value={collectionId}
              onChange={(event) => setCollectionId(event.target.value)}
            >
              <option value="">{t.extractScopeAll}</option>
              {(collectionsQuery.data ?? []).map((collection) => (
                <option key={collection.id} value={collection.id}>
                  {collection.name}
                </option>
              ))}
            </Select>
          </Field>

          <p className="text-sm text-text-muted">{t.extractHeuristicNote}</p>

          <DialogFooter>
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              {strings.common.cancel}
            </Button>
            <Button type="submit" loading={mutation.isPending}>
              {t.extractSubmit}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
