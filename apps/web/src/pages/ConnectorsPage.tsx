import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { PageHeader } from '../components/PageHeader';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { Skeleton } from '../components/ui/Skeleton';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { errorMessage } from '../lib/errors';
import { ingestJobsQueryKey, jobsRefetchInterval } from '../lib/ingest';
import { strings } from '../lib/strings';
import type { IngestJobOut, IngestJobStatus, SourceOut } from '../lib/types';

const t = strings.connectors;

const jobStatusTone: Record<IngestJobStatus, 'neutral' | 'accent' | 'success' | 'danger'> = {
  pending: 'neutral',
  running: 'accent',
  done: 'success',
  failed: 'danger',
};

const sourceStatusTone: Record<SourceOut['status'], 'success' | 'warning' | 'danger'> = {
  active: 'success',
  paused: 'warning',
  error: 'danger',
};

/* ------------------------------------------------------------------ */
/* Ligne de la file d'ingestion                                        */
/* ------------------------------------------------------------------ */

function IngestJobRow({ job }: { job: IngestJobOut }) {
  const queryClient = useQueryClient();
  const [errorOpen, setErrorOpen] = useState(false);

  const retryMutation = useMutation({
    mutationFn: () => api.retryIngestJob(job.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ingestJobsQueryKey });
      toast({ title: t.retryStarted, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const percent = Math.round(Math.min(1, Math.max(0, job.progress)) * 100);
  const stageLabel = job.stage ? (t.stages[job.stage] ?? job.stage) : null;
  const showProgress = job.status === 'pending' || job.status === 'running';

  return (
    <li className="flex flex-col gap-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 truncate text-sm font-medium text-text-primary">
          {job.filename}
        </span>
        <Badge tone={jobStatusTone[job.status]}>{t.jobStatus[job.status]}</Badge>
        {job.status === 'failed' && (
          <Button
            variant="ghost"
            size="sm"
            aria-label={t.retryLabel(job.filename)}
            loading={retryMutation.isPending}
            onClick={() => retryMutation.mutate()}
          >
            {t.retryJob}
          </Button>
        )}
      </div>

      {showProgress && (
        <div className="flex items-center gap-3">
          <div
            role="progressbar"
            aria-label={t.progressLabel(job.filename)}
            aria-valuenow={percent}
            aria-valuemin={0}
            aria-valuemax={100}
            className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2"
          >
            <div
              className="h-full rounded-full bg-accent transition-[width] duration-500 ease-smooth"
              style={{ width: `${percent}%` }}
            />
          </div>
          {stageLabel && (
            <span className="shrink-0 text-xs text-text-muted">{stageLabel}</span>
          )}
        </div>
      )}

      {job.status === 'failed' && job.error && (
        <div className="flex flex-col gap-1">
          <button
            type="button"
            onClick={() => setErrorOpen((value) => !value)}
            aria-expanded={errorOpen}
            className="self-start text-xs font-medium text-danger underline underline-offset-2 hover:no-underline"
          >
            {t.showError}
          </button>
          {errorOpen && (
            <p className="whitespace-pre-wrap rounded-sm bg-danger-soft px-2.5 py-2 text-xs text-danger">
              {job.error}
            </p>
          )}
        </div>
      )}
    </li>
  );
}

/* ------------------------------------------------------------------ */
/* Sections                                                            */
/* ------------------------------------------------------------------ */

function QueueSection() {
  const jobsQuery = useQuery({
    queryKey: ingestJobsQueryKey,
    queryFn: () => api.listIngestJobs(),
    refetchInterval: (query) => jobsRefetchInterval(query.state.data),
  });

  const jobs = jobsQuery.data ?? [];

  return (
    <section aria-labelledby="queue-title" className="flex flex-col gap-3">
      <h2 id="queue-title" className="text-lg font-semibold text-text-primary">
        {t.queueTitle}
      </h2>

      {jobsQuery.isPending ? (
        <div
          role="status"
          aria-label={strings.common.loading}
          className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1"
        >
          {[0, 1, 2].map((index) => (
            <div key={index} className="flex flex-col gap-2 px-4 py-3">
              <Skeleton className="h-4 w-52" />
              <Skeleton className="h-1.5 w-full rounded-full" />
            </div>
          ))}
        </div>
      ) : jobsQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="text-base text-danger">{t.queueLoadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void jobsQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : jobs.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border px-5 py-8 text-center text-sm text-text-muted">
          {t.queueEmpty}
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
          {jobs.map((job) => (
            <IngestJobRow key={job.id} job={job} />
          ))}
        </ul>
      )}
    </section>
  );
}

function SourceRow({ source }: { source: SourceOut }) {
  const lastRunAt = source.last_run?.started_at ?? null;
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 py-3">
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-text-primary">{source.name}</p>
        <p className="truncate text-xs text-text-secondary">
          {t.connectorNames[source.connector_slug] ?? source.connector_slug} ·{' '}
          {source.collection.name}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-3">
        <span className="text-xs text-text-muted">
          {lastRunAt ? t.lastSync(new Date(lastRunAt).toLocaleDateString('fr-FR')) : t.neverSynced}
        </span>
        <Badge tone={sourceStatusTone[source.status]}>{t.sourceStatus[source.status]}</Badge>
      </div>
    </li>
  );
}

function SourcesSection() {
  const sourcesQuery = useQuery({
    queryKey: ['sources'],
    queryFn: () => api.listSources(),
  });

  const sources = sourcesQuery.data ?? [];

  return (
    <section aria-labelledby="sources-title" className="flex flex-col gap-3">
      <h2 id="sources-title" className="text-lg font-semibold text-text-primary">
        {t.sourcesTitle}
      </h2>

      {sourcesQuery.isPending ? (
        <div
          role="status"
          aria-label={strings.common.loading}
          className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1"
        >
          {[0, 1].map((index) => (
            <div key={index} className="px-4 py-3">
              <Skeleton className="h-4 w-48" />
            </div>
          ))}
        </div>
      ) : sourcesQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="text-base text-danger">{t.sourcesLoadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void sourcesQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : sources.length === 0 ? (
        <EmptyState
          title={t.sourcesEmptyTitle}
          description={t.sourcesEmptyDescription}
        />
      ) : (
        <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
          {sources.map((source) => (
            <SourceRow key={source.id} source={source} />
          ))}
        </ul>
      )}
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

export function ConnectorsPage() {
  return (
    <>
      <PageHeader title={t.title} description={t.description} />
      <div className="flex flex-col gap-8">
        <QueueSection />
        <SourcesSection />
      </div>
    </>
  );
}
