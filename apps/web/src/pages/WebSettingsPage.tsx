import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { CheckIcon, GlobeIcon, XIcon } from '../components/icons';
import { PageHeader } from '../components/PageHeader';
import { Button } from '../components/ui/Button';
import { Field } from '../components/ui/Field';
import { Input } from '../components/ui/Input';
import { Skeleton } from '../components/ui/Skeleton';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { cn } from '../lib/cn';
import { errorMessage } from '../lib/errors';
import { strings } from '../lib/strings';
import type { WebProvider, WebSettingsOut } from '../lib/types';

const t = strings.webSettings;

const PROVIDER_ORDER: WebProvider[] = ['none', 'searxng', 'brave'];

/** Formulaire des réglages de recherche web (admin), piloté par l'état serveur. */
function WebSettingsForm({ settings }: { settings: WebSettingsOut }) {
  const queryClient = useQueryClient();

  const [provider, setProvider] = useState<WebProvider>(settings.provider);
  const [searxngUrl, setSearxngUrl] = useState(settings.searxng_url ?? '');
  const [braveKey, setBraveKey] = useState('');
  const [threshold, setThreshold] = useState(settings.confidence_threshold);
  const [maxResults, setMaxResults] = useState(settings.max_results);

  // Ré-aligne les champs sur l'état serveur après un enregistrement réussi (refetch).
  useEffect(() => {
    setProvider(settings.provider);
    setSearxngUrl(settings.searxng_url ?? '');
    setThreshold(settings.confidence_threshold);
    setMaxResults(settings.max_results);
  }, [settings]);

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ['web-settings'] });

  const saveMutation = useMutation({
    mutationFn: () =>
      api.updateWebSettings({
        provider,
        searxng_url: provider === 'searxng' ? searxngUrl.trim() : null,
        ...(provider === 'brave' && braveKey.trim() ? { brave_api_key: braveKey.trim() } : {}),
        confidence_threshold: threshold,
        // min/max HTML ne bloquent que les flèches : un champ vidé (NaN→0) ou
        // une saisie manuelle hors bornes partirait telle quelle au PUT.
        max_results: Math.min(20, Math.max(1, Math.round(maxResults) || 1)),
      }),
    onSuccess: () => {
      setBraveKey('');
      invalidate();
      toast({ title: t.saved, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const testMutation = useMutation({
    mutationFn: () => api.testWebSettings(),
    onSuccess: (result) => {
      toast(
        result.ok
          ? { title: t.testSuccess(result.results), variant: 'success' }
          : { title: t.testFailure, variant: 'danger' },
      );
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saveMutation.isPending) return;
    saveMutation.mutate();
  };

  // Test possible seulement si un fournisseur réel est configuré côté serveur.
  const canTest = settings.provider !== 'none';

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-col gap-5 rounded-lg border border-border bg-surface-1 p-5"
    >
      <Field label={t.providerLabel} hint={t.providerHint}>
        <div role="radiogroup" aria-label={t.providerLabel} className="flex flex-wrap gap-2">
          {PROVIDER_ORDER.map((id) => {
            const active = provider === id;
            return (
              <button
                key={id}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => setProvider(id)}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-sm border px-3 py-1.5 text-sm',
                  'transition-colors duration-150',
                  active
                    ? 'border-web bg-web-soft text-web'
                    : 'border-border text-text-secondary hover:border-border-strong',
                )}
              >
                {id !== 'none' && <GlobeIcon size={13} />}
                {t.providerNames[id]}
              </button>
            );
          })}
        </div>
      </Field>

      {provider === 'searxng' && (
        <Field label={t.searxngUrlLabel} hint={t.searxngUrlHint}>
          <Input
            type="url"
            autoComplete="off"
            placeholder={t.searxngUrlPlaceholder}
            value={searxngUrl}
            onChange={(event) => setSearxngUrl(event.target.value)}
          />
        </Field>
      )}

      {provider === 'brave' && (
        <Field label={t.braveKeyLabel} hint={t.braveKeyHint}>
          <Input
            type="password"
            autoComplete="off"
            // La clé n'est jamais réaffichée : le placeholder indique seulement sa présence.
            placeholder={settings.has_brave_key ? t.braveKeyPlaceholderSet : t.braveKeyPlaceholderEmpty}
            value={braveKey}
            onChange={(event) => setBraveKey(event.target.value)}
          />
        </Field>
      )}

      {provider !== 'none' && (
        <>
          <Field label={t.thresholdLabel} hint={t.thresholdHint}>
            <div className="flex items-center gap-3">
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={threshold}
                aria-label={t.thresholdLabel}
                onChange={(event) => setThreshold(Number(event.target.value))}
                className="h-1.5 flex-1 cursor-pointer accent-[var(--color-web)]"
              />
              <span className="w-10 shrink-0 text-right text-sm tabular-nums text-text-primary">
                {t.thresholdValue(threshold)}
              </span>
            </div>
          </Field>

          <Field label={t.maxResultsLabel} hint={t.maxResultsHint}>
            <Input
              type="number"
              min={1}
              max={20}
              value={maxResults}
              onChange={(event) => setMaxResults(Number(event.target.value))}
              className="w-24"
            />
          </Field>
        </>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" loading={saveMutation.isPending}>
          {t.save}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          loading={testMutation.isPending}
          disabled={!canTest}
          title={canTest ? undefined : t.testNoProvider}
          onClick={() => testMutation.mutate()}
        >
          <CheckIcon size={14} />
          {testMutation.isPending ? t.testing : t.test}
        </Button>
      </div>
    </form>
  );
}

/** Réglages → Recherche web (admin uniquement, garde routeur en amont). */
export function WebSettingsPage() {
  const settingsQuery = useQuery({
    queryKey: ['web-settings'],
    queryFn: () => api.getWebSettings(),
  });

  return (
    <>
      <PageHeader title={t.title} description={t.description} />

      {settingsQuery.isPending ? (
        <div role="status" aria-label={strings.common.loading}>
          <Skeleton className="h-72 w-full rounded-lg" />
        </div>
      ) : settingsQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="flex items-center gap-2 text-base text-danger">
            <XIcon size={16} />
            {t.loadError}
          </p>
          <Button variant="ghost" size="sm" onClick={() => void settingsQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : (
        <WebSettingsForm settings={settingsQuery.data} />
      )}
    </>
  );
}
