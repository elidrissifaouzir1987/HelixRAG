import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/Input';
import { Skeleton } from '../components/ui/Skeleton';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { formatUsd, relativeDate } from '../lib/format';
import { strings } from '../lib/strings';
import type {
  AdminCostByModel,
  AdminStatsOut,
  AdminUserUsage,
} from '../lib/types';

const t = strings.admin;

/* ------------------------------------------------------------------ */
/* Briques de présentation                                             */
/* ------------------------------------------------------------------ */

/** Carte de tableau de bord : titre labellisé + contenu. */
function Card({
  title,
  className = '',
  children,
  labelledBy,
}: {
  title?: string;
  className?: string;
  children: React.ReactNode;
  labelledBy?: string;
}) {
  return (
    <section
      aria-label={labelledBy ? undefined : title}
      aria-labelledby={labelledBy}
      className={`rounded-lg border border-border bg-surface-1 p-5 ${className}`}
    >
      {title && !labelledBy && (
        <h2 className="mb-4 text-sm font-medium uppercase tracking-wide text-text-muted">
          {title}
        </h2>
      )}
      {children}
    </section>
  );
}

/** Une statistique de volume : grand nombre + libellé. */
function VolumeStat({ value, label }: { value: number; label: string }) {
  return (
    <div className="flex flex-col gap-0.5 rounded-md border border-border bg-surface-1 px-4 py-3.5">
      <span className="text-2xl font-semibold tabular-nums tracking-tight text-text-primary">
        {value.toLocaleString('fr-FR')}
      </span>
      <span className="text-sm text-text-secondary">{label}</span>
    </div>
  );
}

/**
 * Micro-barre SVG horizontale d'un modèle : longueur ∝ coût (relative au max),
 * teinte accent, valeur affichée. Pas de librairie de charts.
 */
function CostBar({ item, max }: { item: AdminCostByModel; max: number }) {
  const ratio = max > 0 ? Math.max(item.month_usd / max, item.month_usd > 0 ? 0.04 : 0) : 0;
  const cost = formatUsd(item.month_usd);
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="min-w-0 truncate font-medium text-text-primary">{item.model_id}</span>
        <span className="shrink-0 tabular-nums text-text-secondary">{cost}</span>
      </div>
      <div
        role="img"
        aria-label={t.costBarLabel(item.model_id, cost)}
        className="h-2 w-full overflow-hidden rounded-full bg-surface-2"
      >
        <div
          className="h-full rounded-full bg-accent transition-[width] duration-300 ease-smooth"
          style={{ width: `${Math.round(ratio * 100)}%` }}
        />
      </div>
      <span className="text-xs text-text-muted">{t.costsMessages(item.messages)}</span>
    </div>
  );
}

/** Pastille d'état d'un service (santé). */
function HealthDot({ label, up }: { label: string; up: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span
        aria-hidden="true"
        className={`size-2.5 shrink-0 rounded-full ${up ? 'bg-success' : 'bg-danger'}`}
      />
      <span className="flex-1 text-base text-text-primary">{label}</span>
      <Badge tone={up ? 'success' : 'danger'}>{up ? t.healthUp : t.healthDown}</Badge>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Table utilisateurs + quotas (édition inline)                        */
/* ------------------------------------------------------------------ */

/** Parse une saisie de quota FR (« 12,50 » ou « 12.50 ») en nombre ; vide → null. */
function parseQuota(raw: string): { value: number | null; valid: boolean } {
  const trimmed = raw.trim();
  if (trimmed === '') return { value: null, valid: true };
  const normalized = Number(trimmed.replace(',', '.'));
  if (!Number.isFinite(normalized) || normalized < 0) return { value: null, valid: false };
  return { value: normalized, valid: true };
}

function UserQuotaRow({
  user,
  onSave,
  saving,
}: {
  user: AdminUserUsage;
  onSave: (id: string, monthlyUsd: number | null) => void;
  saving: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState('');

  const start = () => {
    setValue(user.quota_usd == null ? '' : String(user.quota_usd).replace('.', ','));
    setEditing(true);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const { value: parsed, valid } = parseQuota(value);
    if (!valid) {
      toast({ title: t.quotaError, variant: 'danger' });
      return;
    }
    onSave(user.id, parsed);
    setEditing(false);
  };

  return (
    <tr>
      <td className="px-5 py-3.5 text-base font-medium text-text-primary">{user.email}</td>
      <td className="px-5 py-3.5 text-base tabular-nums text-text-secondary">
        {formatUsd(user.month_cost_usd)}
      </td>
      <td className="px-5 py-3.5">
        {editing ? (
          <form onSubmit={submit} className="flex items-center gap-2">
            <span className="text-text-muted" aria-hidden="true">
              $
            </span>
            <Input
              type="text"
              inputMode="decimal"
              autoFocus
              value={value}
              onChange={(event) => setValue(event.target.value)}
              placeholder={t.quotaPlaceholder}
              aria-label={t.editQuotaLabel(user.email)}
              className="h-8 w-28"
            />
            <Button type="submit" size="sm" loading={saving} disabled={saving}>
              {t.saveQuota}
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
              {t.cancelQuota}
            </Button>
          </form>
        ) : (
          <button
            type="button"
            onClick={start}
            aria-label={t.editQuotaLabel(user.email)}
            className="inline-flex items-center gap-2 rounded-sm px-2 py-1 text-base text-text-primary transition-colors duration-150 hover:bg-surface-2"
          >
            {user.quota_usd == null ? (
              <Badge tone="neutral">{t.quotaInherited}</Badge>
            ) : (
              <span className="tabular-nums font-medium">{formatUsd(user.quota_usd)}</span>
            )}
          </button>
        )}
      </td>
    </tr>
  );
}

/* ------------------------------------------------------------------ */
/* Réglage du quota global                                             */
/* ------------------------------------------------------------------ */

function GlobalQuota() {
  const queryClient = useQueryClient();
  const quotaQuery = useQuery({ queryKey: ['admin', 'quota'], queryFn: () => api.getQuota() });
  const [value, setValue] = useState('');

  // Reflète la valeur serveur dès qu'elle arrive (ou après enregistrement).
  useEffect(() => {
    const server = quotaQuery.data?.default_monthly_usd;
    setValue(server == null ? '' : String(server).replace('.', ','));
  }, [quotaQuery.data?.default_monthly_usd]);

  const mutation = useMutation({
    mutationFn: (next: number | null) => api.updateQuota(next),
    onSuccess: () => {
      toast({ title: t.globalQuotaSaved, variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'quota'] });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'stats'] });
    },
    onError: () => toast({ title: t.quotaError, variant: 'danger' }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const { value: parsed, valid } = parseQuota(value);
    if (!valid) {
      toast({ title: t.quotaError, variant: 'danger' });
      return;
    }
    mutation.mutate(parsed);
  };

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
      <div className="flex flex-col gap-1.5">
        <label htmlFor="global-quota" className="text-sm font-medium text-text-secondary">
          {t.globalQuotaLabel}
        </label>
        <div className="flex items-center gap-2">
          <span className="text-text-muted" aria-hidden="true">
            $
          </span>
          <Input
            id="global-quota"
            type="text"
            inputMode="decimal"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder={t.globalQuotaUnlimited}
            className="w-40"
            aria-describedby="global-quota-hint"
          />
        </div>
        <p id="global-quota-hint" className="max-w-md text-sm text-text-muted">
          {t.globalQuotaHint}
        </p>
      </div>
      <Button type="submit" loading={mutation.isPending} disabled={mutation.isPending}>
        {strings.common.save}
      </Button>
    </form>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

function DashboardSkeleton() {
  return (
    <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {[0, 1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="h-20 rounded-md" />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Skeleton className="h-56 rounded-lg" />
        <Skeleton className="h-56 rounded-lg" />
      </div>
    </div>
  );
}

/** Tableau de bord d'administration (006-admin-packaging, admin uniquement). */
export function AdminPage() {
  const queryClient = useQueryClient();
  const statsQuery = useQuery({ queryKey: ['admin', 'stats'], queryFn: () => api.getAdminStats() });

  const userQuotaMutation = useMutation({
    mutationFn: ({ id, monthlyUsd }: { id: string; monthlyUsd: number | null }) =>
      api.updateUserQuota(id, monthlyUsd),
    onSuccess: () => {
      toast({ title: t.quotaSaved, variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'stats'] });
    },
    onError: () => toast({ title: t.quotaError, variant: 'danger' }),
  });

  return (
    <>
      <PageHeader title={t.title} description={t.description} />

      {statsQuery.isPending ? (
        <DashboardSkeleton />
      ) : statsQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="text-base text-danger">{t.loadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void statsQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : (
        <Dashboard stats={statsQuery.data} onSaveUserQuota={userQuotaMutation} />
      )}
    </>
  );
}

function Dashboard({
  stats,
  onSaveUserQuota,
}: {
  stats: AdminStatsOut;
  onSaveUserQuota: {
    mutate: (input: { id: string; monthlyUsd: number | null }) => void;
    isPending: boolean;
  };
}) {
  const { volumes, costs, quality, health, users } = stats;
  const maxModelCost = Math.max(0, ...costs.by_model.map((m) => m.month_usd));
  const noSourcePct = Math.round(quality.no_source_rate_30d * 100);

  return (
    <div className="flex flex-col gap-6">
      {/* Rangée volumes */}
      <section aria-label={t.volumesLabel} className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <VolumeStat value={volumes.documents} label={t.volumeDocuments} />
        <VolumeStat value={volumes.chunks} label={t.volumeChunks} />
        <VolumeStat value={volumes.entities} label={t.volumeEntities} />
        <VolumeStat value={volumes.conversations} label={t.volumeConversations} />
        <VolumeStat value={volumes.users} label={t.volumeUsers} />
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Carte coûts */}
        <Card labelledBy="card-costs" className="flex flex-col">
          <div className="mb-4 flex items-baseline justify-between gap-3">
            <h2 id="card-costs" className="text-sm font-medium uppercase tracking-wide text-text-muted">
              {t.costsTitle}
            </h2>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-3xl font-semibold tracking-tight text-text-primary">
              {formatUsd(costs.month_usd)}
            </span>
            <span className="text-sm text-text-secondary">{t.costsMonthLabel}</span>
          </div>
          <p className="mt-1 text-sm text-text-muted">{t.costsTotalLabel(formatUsd(costs.total_usd))}</p>

          {costs.by_model.length === 0 ? (
            <p className="mt-4 text-base text-text-muted">{t.costsEmpty}</p>
          ) : (
            <>
              <p className="mb-2 mt-5 text-xs font-medium uppercase tracking-wide text-text-muted">
                {t.costsByModelLabel}
              </p>
              <div className="flex flex-col gap-3">
                {costs.by_model.map((m) => (
                  <CostBar key={m.model_id} item={m} max={maxModelCost} />
                ))}
              </div>
            </>
          )}

          {costs.by_provider.length > 0 && (
            <>
              <p className="mb-2 mt-5 text-xs font-medium uppercase tracking-wide text-text-muted">
                {t.costsByProviderLabel}
              </p>
              <ul className="flex flex-wrap gap-x-4 gap-y-1.5">
                {costs.by_provider.map((p) => (
                  <li key={p.provider} className="flex items-center gap-1.5 text-sm">
                    <span className="text-text-secondary">{p.provider}</span>
                    <span className="tabular-nums font-medium text-text-primary">
                      {formatUsd(p.month_usd)}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Card>

        {/* Carte santé */}
        <Card title={t.healthTitle} className="flex flex-col gap-4">
          <div className="flex flex-col gap-3">
            <HealthDot label={t.healthApi} up={health.api} />
            <HealthDot label={t.healthMl} up={health.ml} />
            <HealthDot label={t.healthOllama} up={health.ollama} />
          </div>
          <div className="flex flex-col gap-2 border-t border-border pt-4 text-base">
            <div className="flex items-center justify-between gap-3">
              <span className="text-text-secondary">{t.pendingJobsLabel}</span>
              {health.pending_jobs > 0 ? (
                <Link to="/connectors" className="text-accent underline underline-offset-2 hover:no-underline">
                  {t.pendingJobsValue(health.pending_jobs)}
                </Link>
              ) : (
                <span className="tabular-nums text-text-primary">{health.pending_jobs}</span>
              )}
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="text-text-secondary">{t.sourcesInErrorLabel}</span>
              <span
                className={health.sources_in_error > 0 ? 'font-medium text-danger' : 'text-text-primary'}
              >
                {t.sourcesInErrorValue(health.sources_in_error)}
              </span>
            </div>
          </div>
        </Card>
      </div>

      {/* Carte qualité */}
      <Card title={t.qualityTitle}>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Taux « aucune source » */}
          <div>
            <p className="text-sm text-text-secondary">{t.noSourceRateLabel}</p>
            <p className="mt-1 text-4xl font-semibold tracking-tight text-text-primary">
              {noSourcePct}
              <span className="text-2xl text-text-muted">%</span>
            </p>
            <p className="mt-2 text-sm text-text-muted">{t.noSourceRateHint}</p>
          </div>

          {/* Top documents cités */}
          <div>
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-text-muted">
              {t.topDocumentsLabel}
            </p>
            {quality.top_documents.length === 0 ? (
              <p className="text-base text-text-muted">{t.topDocumentsEmpty}</p>
            ) : (
              <ol className="flex flex-col gap-1">
                {quality.top_documents.map((doc) => (
                  <li key={doc.id}>
                    <Link
                      to={`/library/${doc.id}`}
                      className="flex items-baseline justify-between gap-3 rounded-sm px-1.5 py-1 text-base text-text-primary transition-colors duration-150 hover:bg-surface-2 hover:text-accent"
                    >
                      <span className="min-w-0 truncate">{doc.title}</span>
                      <span className="shrink-0 tabular-nums text-sm text-text-muted">
                        {t.citationsCount(doc.citations)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ol>
            )}
          </div>

          {/* Dernières questions */}
          <div>
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-text-muted">
              {t.recentQuestionsLabel}
            </p>
            {quality.recent_questions.length === 0 ? (
              <p className="text-base text-text-muted">{t.recentQuestionsEmpty}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {quality.recent_questions.map((q, index) => (
                  <li key={index} className="flex flex-col gap-0.5">
                    <span className="line-clamp-2 text-base text-text-primary">{q.content}</span>
                    <span className="flex flex-wrap items-center gap-x-2 text-xs text-text-muted">
                      {q.model_id && <span className="truncate">{q.model_id}</span>}
                      {q.model_id && <span aria-hidden="true">·</span>}
                      <span>{relativeDate(q.created_at)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </Card>

      {/* Table utilisateurs + quotas */}
      <Card title={t.usersTitle}>
        <div className="overflow-x-auto rounded-md border border-border">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className="px-5 py-3 text-sm font-medium text-text-secondary">
                  {t.colUser}
                </th>
                <th scope="col" className="px-5 py-3 text-sm font-medium text-text-secondary">
                  {t.colMonthCost}
                </th>
                <th scope="col" className="px-5 py-3 text-sm font-medium text-text-secondary">
                  {t.colQuota}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {users.map((user) => (
                <UserQuotaRow
                  key={user.id}
                  user={user}
                  saving={onSaveUserQuota.isPending}
                  onSave={(id, monthlyUsd) => onSaveUserQuota.mutate({ id, monthlyUsd })}
                />
              ))}
            </tbody>
          </table>
        </div>

        <div className="mt-6 border-t border-border pt-5">
          <h3 className="text-base font-semibold text-text-primary">{t.globalQuotaTitle}</h3>
          <div className="mt-3">
            <GlobalQuota />
          </div>
        </div>
      </Card>
    </div>
  );
}
