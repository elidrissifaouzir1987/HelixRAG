import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import type { FormEvent } from 'react';
import { CheckIcon, TrashIcon, XIcon } from '../components/icons';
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
import { Field } from '../components/ui/Field';
import { Input } from '../components/ui/Input';
import { Skeleton } from '../components/ui/Skeleton';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { errorMessage } from '../lib/errors';
import { formatDate } from '../lib/format';
import { strings } from '../lib/strings';
import type { ProviderId, ProviderOut, ProviderStatus } from '../lib/types';

const t = strings.providers;

/** Fournisseurs affichés, dans l'ordre. `openai_compat` porte un champ base_url. */
const PROVIDER_ORDER: ProviderId[] = ['anthropic', 'openai', 'google', 'openai_compat'];

const statusTone: Record<ProviderStatus, 'neutral' | 'warning' | 'success' | 'danger'> = {
  unset: 'neutral',
  unverified: 'warning',
  valid: 'success',
  invalid: 'danger',
};

/** Carte d'un fournisseur : statut, saisie write-only, test, suppression. */
function ProviderCard({ provider }: { provider: ProviderOut }) {
  const queryClient = useQueryClient();
  const id = provider.provider;
  const isCompat = id === 'openai_compat';

  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState(provider.base_url ?? '');
  const [removeOpen, setRemoveOpen] = useState(false);

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ['providers'] });

  const saveMutation = useMutation({
    mutationFn: () =>
      api.upsertProvider(id, {
        api_key: apiKey,
        ...(isCompat && baseUrl.trim() ? { base_url: baseUrl.trim() } : {}),
      }),
    onSuccess: () => {
      setApiKey('');
      invalidate();
      toast({ title: t.saved, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const verifyMutation = useMutation({
    mutationFn: () => api.verifyProvider(id),
    onSuccess: (result) => {
      invalidate();
      toast(
        result.status === 'valid'
          ? { title: t.verifySuccess, variant: 'success' }
          : { title: t.verifyInvalid, variant: 'danger' },
      );
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const removeMutation = useMutation({
    mutationFn: () => api.deleteProvider(id),
    onSuccess: () => {
      setRemoveOpen(false);
      setApiKey('');
      setBaseUrl('');
      invalidate();
      toast({ title: t.removed, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const configured = provider.status !== 'unset';
  const canSave = apiKey.trim().length > 0 && (!isCompat || baseUrl.trim().length > 0);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSave || saveMutation.isPending) return;
    saveMutation.mutate();
  };

  return (
    <section className="rounded-lg border border-border bg-surface-1 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-text-primary">{t.names[id]}</h2>
          <p className="mt-0.5 text-sm text-text-secondary">{t.descriptions[id]}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <Badge tone={statusTone[provider.status]}>{t.status[provider.status]}</Badge>
          {provider.verified_at && (
            <span className="text-xs text-text-muted">
              {t.verifiedAt(formatDate(provider.verified_at))}
            </span>
          )}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-4">
        {isCompat && (
          <Field label={t.baseUrlLabel} hint={t.baseUrlHint}>
            <Input
              type="url"
              autoComplete="off"
              placeholder={t.baseUrlPlaceholder}
              value={baseUrl}
              onChange={(event) => setBaseUrl(event.target.value)}
            />
          </Field>
        )}
        <Field label={t.apiKeyLabel}>
          <Input
            type="password"
            autoComplete="off"
            // La clé n'est jamais réaffichée : le placeholder indique seulement qu'elle existe.
            placeholder={configured ? t.apiKeyPlaceholderSet : t.apiKeyPlaceholderEmpty}
            value={apiKey}
            onChange={(event) => setApiKey(event.target.value)}
          />
        </Field>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" size="sm" loading={saveMutation.isPending} disabled={!canSave}>
            {t.save}
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            loading={verifyMutation.isPending}
            disabled={!configured}
            onClick={() => verifyMutation.mutate()}
          >
            <CheckIcon size={14} />
            {verifyMutation.isPending ? t.testing : t.test}
          </Button>
          {configured && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="ml-auto text-danger hover:bg-danger-soft"
              onClick={() => setRemoveOpen(true)}
            >
              <TrashIcon size={14} />
              {t.remove}
            </Button>
          )}
        </div>
      </form>

      {removeOpen && (
        <Dialog open onOpenChange={(open) => !open && setRemoveOpen(false)}>
          <DialogContent>
            <DialogTitle>{t.removeTitle}</DialogTitle>
            <DialogDescription>{t.removeConfirm(t.names[id])}</DialogDescription>
            <DialogFooter>
              <Button variant="ghost" onClick={() => setRemoveOpen(false)}>
                {strings.common.cancel}
              </Button>
              <Button
                variant="danger"
                loading={removeMutation.isPending}
                onClick={() => removeMutation.mutate()}
              >
                {strings.common.delete}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </section>
  );
}

/** Réglages → Fournisseurs (admin uniquement, garde routeur en amont). */
export function ProvidersPage() {
  const providersQuery = useQuery({
    queryKey: ['providers'],
    queryFn: () => api.listProviders(),
  });

  // On affiche toujours les 4 fournisseurs, en complétant ceux absents de la réponse
  // par un état « non configuré » : l'admin peut en enregistrer un nouveau.
  const byId = new Map((providersQuery.data ?? []).map((p) => [p.provider, p]));
  const providers: ProviderOut[] = PROVIDER_ORDER.map(
    (id) => byId.get(id) ?? { provider: id, status: 'unset', verified_at: null },
  );

  return (
    <>
      <PageHeader title={t.title} description={t.description} />

      {providersQuery.isPending ? (
        <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-40 w-full rounded-lg" />
          ))}
        </div>
      ) : providersQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="flex items-center gap-2 text-base text-danger">
            <XIcon size={16} />
            {t.loadError}
          </p>
          <Button variant="ghost" size="sm" onClick={() => void providersQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          {providers.map((provider) => (
            <ProviderCard key={provider.provider} provider={provider} />
          ))}
        </div>
      )}
    </>
  );
}
