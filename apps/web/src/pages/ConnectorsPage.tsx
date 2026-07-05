import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import type { ComponentType, FormEvent } from 'react';
import { PageHeader } from '../components/PageHeader';
import {
  ChevronDownIcon,
  CloudIcon,
  CodeIcon,
  DotsIcon,
  ExternalLinkIcon,
  FolderIcon,
  GitIcon,
  PauseIcon,
  PlayIcon,
  PlusIcon,
  RefreshIcon,
  UploadIcon,
} from '../components/icons';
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
import { Spinner } from '../components/ui/Spinner';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { ApiError, errorMessage } from '../lib/errors';
import { formatDate } from '../lib/format';
import { INGEST_POLL_INTERVAL_MS, ingestJobsQueryKey, jobsRefetchInterval } from '../lib/ingest';
import { strings } from '../lib/strings';
import type {
  ConnectorConfigSchema,
  ConnectorOut,
  ConnectorPropertySchema,
  IngestJobOut,
  IngestJobStatus,
  SourceCreateInput,
  SourceOut,
  SourceRunOut,
} from '../lib/types';
import { useAuthStore } from '../stores/auth';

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

const runStatusTone: Record<SourceRunOut['status'], 'accent' | 'success' | 'danger'> = {
  running: 'accent',
  success: 'success',
  error: 'danger',
};

/** Icône par connecteur (fallback : nuage). */
const connectorIcons: Record<string, ComponentType<{ size?: number }>> = {
  upload: UploadIcon,
  folder: FolderIcon,
  git: GitIcon,
  gdrive: CloudIcon,
  code: CodeIcon,
};

function ConnectorIcon({ slug }: { slug: string }) {
  const Icon = connectorIcons[slug] ?? CloudIcon;
  return (
    <div
      aria-hidden="true"
      className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent"
    >
      <Icon size={16} />
    </div>
  );
}

/** True si la source a un run en cours (état « sync en cours »). */
function isSyncing(source: SourceOut): boolean {
  return source.last_run?.status === 'running';
}

/** URL d'autorisation Google Drive si la source n'est pas encore autorisée. */
function gdriveAuthorizeUrl(source: SourceOut): string | null {
  if (source.connector_slug !== 'gdrive') return null;
  const url = source.config?.authorize_url;
  return typeof url === 'string' && url.length > 0 ? url : null;
}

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
          {stageLabel && <span className="shrink-0 text-xs text-text-muted">{stageLabel}</span>}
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
/* Formulaire généré depuis un JSON Schema simple                      */
/* ------------------------------------------------------------------ */

type ConfigValue = string | boolean | string[];
type ConfigState = Record<string, ConfigValue>;

/** Valeur initiale d'un champ selon son schéma (et un éventuel préréglage). */
function initialFieldValue(schema: ConnectorPropertySchema, preset?: unknown): ConfigValue {
  if (schema.type === 'boolean') {
    if (typeof preset === 'boolean') return preset;
    return typeof schema.default === 'boolean' ? schema.default : false;
  }
  if (schema.type === 'array') {
    if (Array.isArray(preset)) return preset.map(String);
    return [];
  }
  if (preset != null && typeof preset !== 'object') return String(preset);
  return typeof schema.default === 'string' ? schema.default : '';
}

/** Construit l'état initial du formulaire depuis les propriétés du schéma. */
function initialConfig(schema: ConnectorConfigSchema, preset: Record<string, unknown> = {}): ConfigState {
  const state: ConfigState = {};
  for (const [key, prop] of Object.entries(schema.properties ?? {})) {
    state[key] = initialFieldValue(prop, preset[key]);
  }
  return state;
}

/** Sérialise l'état du formulaire vers le corps `config` attendu par l'API. */
function serializeConfig(schema: ConnectorConfigSchema, state: ConfigState): Record<string, unknown> {
  const config: Record<string, unknown> = {};
  for (const [key, prop] of Object.entries(schema.properties ?? {})) {
    const value = state[key];
    if (prop.type === 'array' && Array.isArray(value)) {
      config[key] = value.map((v) => v.trim()).filter(Boolean);
    } else {
      config[key] = value;
    }
  }
  return config;
}

interface SchemaFieldProps {
  name: string;
  schema: ConnectorPropertySchema;
  required: boolean;
  value: ConfigValue;
  error?: string | null;
  onChange: (value: ConfigValue) => void;
}

function SchemaField({ name, schema, required, value, error, onChange }: SchemaFieldProps) {
  const label = schema.title ?? name;
  const suffix = required ? '' : ` (${strings.common.optional})`;

  // Booléen → Select Oui/Non (accessible, natif).
  if (schema.type === 'boolean') {
    return (
      <Field label={`${label}${suffix}`} hint={schema.description} error={error}>
        <Select
          value={value === true ? 'true' : 'false'}
          onChange={(event) => onChange(event.target.value === 'true')}
        >
          <option value="true">{t.yesNo(true)}</option>
          <option value="false">{t.yesNo(false)}</option>
        </Select>
      </Field>
    );
  }

  // Tableau de chaînes → une valeur par ligne.
  if (schema.type === 'array') {
    const text = Array.isArray(value) ? value.join('\n') : '';
    return (
      <Field
        label={`${label}${suffix}`}
        hint={schema.description ?? 'Une valeur par ligne.'}
        error={error}
      >
        <textarea
          value={text}
          rows={3}
          onChange={(event) => onChange(event.target.value.split('\n'))}
          className="w-full rounded-sm border border-border bg-surface-1 px-3 py-2 text-base text-text-primary placeholder:text-text-muted transition-[border-color,box-shadow] duration-150 ease-smooth hover:border-border-strong focus:border-accent focus:outline-none focus:ring-2 focus:ring-ring/25 aria-invalid:border-danger"
          aria-invalid={error ? true : undefined}
        />
      </Field>
    );
  }

  // string (défaut) — masqué si format password.
  const isSecret = schema.format === 'password';
  return (
    <Field label={`${label}${suffix}`} hint={schema.description} error={error}>
      <Input
        type={isSecret ? 'password' : 'text'}
        value={typeof value === 'string' ? value : ''}
        required={required}
        onChange={(event) => onChange(event.target.value)}
      />
    </Field>
  );
}

/* ------------------------------------------------------------------ */
/* Dialog d'ajout : étape 1 (connecteur) → étape 2 (formulaire)        */
/* ------------------------------------------------------------------ */

/** Connecteurs proposables à la création (l'upload est implicite → exclu). */
const CREATABLE_SLUGS = ['folder', 'git', 'gdrive'];

function AddSourceDialog({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [connector, setConnector] = useState<ConnectorOut | null>(null);

  const connectorsQuery = useQuery({
    queryKey: ['connectors'],
    queryFn: () => api.listConnectors(),
  });
  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
  });

  const creatable = (connectorsQuery.data ?? []).filter((c) => CREATABLE_SLUGS.includes(c.slug));

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="w-[min(34rem,calc(100vw-2rem))]">
        {connector === null ? (
          <>
            <DialogTitle>{t.addSourceTitle}</DialogTitle>
            <DialogDescription>{t.pickConnectorDescription}</DialogDescription>
            {connectorsQuery.isPending ? (
              <div className="mt-5 grid gap-3" role="status" aria-label={strings.common.loading}>
                {[0, 1, 2].map((index) => (
                  <Skeleton key={index} className="h-16 rounded-md" />
                ))}
              </div>
            ) : connectorsQuery.isError ? (
              <p className="mt-5 rounded-sm bg-danger-soft px-3 py-2 text-sm text-danger">
                {t.sourcesLoadError}
              </p>
            ) : (
              <div className="mt-5 grid gap-3">
                {creatable.map((c) => (
                  <button
                    key={c.slug}
                    type="button"
                    onClick={() => setConnector(c)}
                    className="flex items-start gap-3 rounded-md border border-border bg-surface-1 p-4 text-left transition-colors duration-150 hover:border-border-strong hover:bg-surface-2 focus:border-accent focus:outline-none focus:ring-2 focus:ring-ring/25"
                  >
                    <ConnectorIcon slug={c.slug} />
                    <div className="min-w-0">
                      <p className="text-base font-medium text-text-primary">{c.title}</p>
                      <p className="mt-0.5 text-sm text-text-secondary">
                        {t.connectorDescriptions[c.slug] ?? c.description}
                      </p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          <ConfigureSourceStep
            connector={connector}
            collections={collectionsQuery.data ?? []}
            onBack={() => setConnector(null)}
            onCreated={() => {
              void queryClient.invalidateQueries({ queryKey: ['sources'] });
              onClose();
            }}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

interface ConfigureSourceStepProps {
  connector: ConnectorOut;
  collections: { id: string; name: string }[];
  onBack: () => void;
  onCreated: () => void;
}

function ConfigureSourceStep({ connector, collections, onBack, onCreated }: ConfigureSourceStepProps) {
  const schema = connector.config_schema;
  const requiredKeys = new Set(schema.required ?? []);

  const [name, setName] = useState('');
  const [collectionId, setCollectionId] = useState('');
  const [schedule, setSchedule] = useState('');
  const [config, setConfig] = useState<ConfigState>(() => initialConfig(schema));
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const createMutation = useMutation({
    mutationFn: (input: SourceCreateInput) => api.createSource(input),
    onSuccess: () => {
      toast({ title: t.sourceCreated, variant: 'success' });
      onCreated();
    },
    onError: (error) => {
      // 422 : on tente d'extraire des erreurs champ par champ.
      if (error instanceof ApiError && error.status === 422) {
        const details = extractFieldErrors(error);
        if (details) {
          setFieldErrors(details);
          setSummaryError(null);
          return;
        }
        setSummaryError(t.sourceInvalid);
        return;
      }
      toast({ title: errorMessage(error), variant: 'danger' });
    },
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (createMutation.isPending || !name.trim() || !collectionId) return;
    setFieldErrors({});
    setSummaryError(null);
    createMutation.mutate({
      connector_slug: connector.slug,
      name: name.trim(),
      collection_id: collectionId,
      config: serializeConfig(schema, config),
      schedule: schedule.trim() || undefined,
    });
  };

  const properties = Object.entries(schema.properties ?? {});

  return (
    <>
      <DialogTitle>{t.configureConnectorTitle(connector.title)}</DialogTitle>
      <DialogDescription>{t.configureConnectorDescription}</DialogDescription>

      <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
        <Field label={t.sourceNameLabel} hint={t.sourceNameHint}>
          <Input value={name} onChange={(event) => setName(event.target.value)} required autoFocus />
        </Field>

        <Field label={t.collectionLabel}>
          <Select
            value={collectionId}
            onChange={(event) => setCollectionId(event.target.value)}
            required
          >
            <option value="">{t.selectCollection}</option>
            {collections.map((collection) => (
              <option key={collection.id} value={collection.id}>
                {collection.name}
              </option>
            ))}
          </Select>
        </Field>

        {properties.map(([key, prop]) => (
          <SchemaField
            key={key}
            name={key}
            schema={prop}
            required={requiredKeys.has(key)}
            value={config[key] ?? ''}
            error={fieldErrors[key]}
            onChange={(value) => setConfig((prev) => ({ ...prev, [key]: value }))}
          />
        ))}

        <Field label={`${t.scheduleLabel} (${strings.common.optional})`} hint={t.scheduleHint}>
          <Input
            value={schedule}
            onChange={(event) => setSchedule(event.target.value)}
            placeholder="0 * * * *"
          />
        </Field>

        {summaryError && (
          <p role="alert" className="rounded-sm bg-danger-soft px-3 py-2 text-sm text-danger">
            {summaryError}
          </p>
        )}

        <DialogFooter>
          <Button variant="ghost" onClick={onBack}>
            {t.back}
          </Button>
          <Button type="submit" loading={createMutation.isPending} disabled={!name.trim() || !collectionId}>
            {t.createSource}
          </Button>
        </DialogFooter>
      </form>
    </>
  );
}

/**
 * Extrait des erreurs champ par champ d'une 422 dont le message serveur
 * évoque des chemins config.<champ>. Retourne null si rien d'exploitable.
 */
function extractFieldErrors(error: ApiError): Record<string, string> | null {
  const message = error.message;
  if (!message) return null;
  const matches = message.matchAll(/config\.([A-Za-z0-9_]+)\s*[:=-]?\s*([^;\n]+)/g);
  const result: Record<string, string> = {};
  for (const match of matches) {
    result[match[1]] = match[2].trim();
  }
  return Object.keys(result).length > 0 ? result : null;
}

/* ------------------------------------------------------------------ */
/* Dialog d'édition                                                    */
/* ------------------------------------------------------------------ */

function EditSourceDialog({
  source,
  connector,
  onClose,
}: {
  source: SourceOut;
  connector: ConnectorOut | undefined;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const schema = connector?.config_schema ?? { type: 'object', properties: {} };
  const requiredKeys = new Set(schema.required ?? []);

  const [name, setName] = useState(source.name);
  const [schedule, setSchedule] = useState(source.schedule ?? '');
  const [config, setConfig] = useState<ConfigState>(() => initialConfig(schema, source.config));

  const updateMutation = useMutation({
    mutationFn: () =>
      api.updateSource(source.id, {
        name: name.trim(),
        schedule: schedule.trim() || null,
        ...(connector ? { config: serializeConfig(schema, config) } : {}),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['sources'] });
      toast({ title: t.sourceUpdated, variant: 'success' });
      onClose();
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (updateMutation.isPending || !name.trim()) return;
    updateMutation.mutate();
  };

  const properties = Object.entries(schema.properties ?? {});

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="w-[min(34rem,calc(100vw-2rem))]">
        <DialogTitle>{t.editSourceTitle(source.name)}</DialogTitle>
        <DialogDescription>{t.editSourceDescription}</DialogDescription>
        <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
          <Field label={t.sourceNameLabel}>
            <Input value={name} onChange={(event) => setName(event.target.value)} required autoFocus />
          </Field>

          {properties.map(([key, prop]) => (
            <SchemaField
              key={key}
              name={key}
              schema={prop}
              required={requiredKeys.has(key)}
              value={config[key] ?? ''}
              onChange={(value) => setConfig((prev) => ({ ...prev, [key]: value }))}
            />
          ))}

          <Field label={`${t.scheduleLabel} (${strings.common.optional})`} hint={t.scheduleHint}>
            <Input
              value={schedule}
              onChange={(event) => setSchedule(event.target.value)}
              placeholder="0 * * * *"
            />
          </Field>

          <DialogFooter>
            <Button variant="ghost" onClick={onClose}>
              {strings.common.cancel}
            </Button>
            <Button type="submit" loading={updateMutation.isPending} disabled={!name.trim()}>
              {strings.common.save}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ */
/* Encart d'autorisation Google Drive                                  */
/* ------------------------------------------------------------------ */

function GdriveAuthorizeCard({ source, authorizeUrl }: { source: SourceOut; authorizeUrl: string }) {
  const queryClient = useQueryClient();
  const [code, setCode] = useState('');

  const authorizeMutation = useMutation({
    mutationFn: () => api.authorizeGdrive(source.id, code.trim()),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['sources'] });
      toast({ title: t.gdriveAuthorized, variant: 'success' });
      setCode('');
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (authorizeMutation.isPending || !code.trim()) return;
    authorizeMutation.mutate();
  };

  return (
    <div className="mt-3 flex flex-col gap-3 rounded-md border border-warning/40 bg-warning-soft px-4 py-3">
      <div>
        <p className="text-sm font-semibold text-text-primary">{t.gdriveAuthTitle}</p>
        <p className="mt-0.5 text-sm text-text-secondary">{t.gdriveAuthDescription}</p>
      </div>
      <a
        href={authorizeUrl}
        target="_blank"
        rel="noreferrer noopener"
        className="inline-flex w-fit items-center gap-1.5 text-sm font-medium text-accent underline underline-offset-2 hover:no-underline"
      >
        <ExternalLinkIcon size={14} />
        {t.gdriveOpenAuth}
      </a>
      <form onSubmit={handleSubmit} className="flex items-end gap-2">
        <Field label={t.gdriveCodeLabel} className="flex-1">
          <Input
            value={code}
            onChange={(event) => setCode(event.target.value)}
            placeholder={t.gdriveCodePlaceholder}
          />
        </Field>
        <Button type="submit" size="sm" loading={authorizeMutation.isPending} disabled={!code.trim()}>
          {t.gdriveAuthorize}
        </Button>
      </form>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Historique des runs (dépliable)                                     */
/* ------------------------------------------------------------------ */

function RunErrorToggle({ error }: { error: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-col gap-1">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="self-start text-xs font-medium text-danger underline underline-offset-2 hover:no-underline"
      >
        {open ? t.hideRunError : t.showRunError}
      </button>
      {open && (
        <p className="whitespace-pre-wrap rounded-sm bg-danger-soft px-2.5 py-2 text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

function runDurationSeconds(run: SourceRunOut): number | null {
  if (!run.finished_at) return null;
  const start = new Date(run.started_at).getTime();
  const end = new Date(run.finished_at).getTime();
  if (Number.isNaN(start) || Number.isNaN(end)) return null;
  return Math.max(0, Math.round((end - start) / 1000));
}

function SourceRuns({ sourceId }: { sourceId: string }) {
  const runsQuery = useQuery({
    queryKey: ['sources', sourceId, 'runs'],
    queryFn: () => api.listSourceRuns(sourceId, { limit: 10 }),
  });

  if (runsQuery.isPending) {
    return (
      <div className="flex justify-center py-4" role="status" aria-label={strings.common.loading}>
        <Spinner className="text-accent" />
      </div>
    );
  }
  if (runsQuery.isError) {
    return <p className="px-1 py-2 text-sm text-danger">{t.runsLoadError}</p>;
  }
  const runs = runsQuery.data ?? [];
  if (runs.length === 0) {
    return <p className="px-1 py-2 text-sm text-text-muted">{t.runsEmpty}</p>;
  }

  return (
    <ul className="flex flex-col gap-2">
      {runs.map((run) => {
        const duration = runDurationSeconds(run);
        const stats = run.stats as {
          discovered?: number;
          ingested?: number;
          removed?: number;
          failed?: number;
        };
        const statsLine = t.syncStats(stats);
        return (
          <li key={run.id} className="flex flex-col gap-1 rounded-sm bg-surface-2 px-3 py-2">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <Badge tone={runStatusTone[run.status]}>{t.runStatus[run.status]}</Badge>
              <span className="text-xs text-text-secondary">
                {formatDate(run.started_at)}
              </span>
              <span className="text-xs text-text-muted">
                {duration === null ? t.runOngoing : t.runDuration(duration)}
              </span>
            </div>
            {statsLine && <p className="text-xs text-text-secondary">{statsLine}</p>}
            {run.status === 'error' && run.error && <RunErrorToggle error={run.error} />}
          </li>
        );
      })}
    </ul>
  );
}

/* ------------------------------------------------------------------ */
/* Carte d'une source                                                  */
/* ------------------------------------------------------------------ */

interface SourceCardProps {
  source: SourceOut;
  isAdmin: boolean;
  onEdit: (source: SourceOut) => void;
  onDelete: (source: SourceOut) => void;
}

function SourceCard({ source, isAdmin, onEdit, onDelete }: SourceCardProps) {
  const queryClient = useQueryClient();
  const [runsOpen, setRunsOpen] = useState(false);

  const syncing = isSyncing(source);
  const authorizeUrl = gdriveAuthorizeUrl(source);
  const lastRun = source.last_run;
  const lastRunAt = lastRun?.started_at ?? null;
  const stats = (lastRun?.stats ?? {}) as {
    discovered?: number;
    ingested?: number;
    removed?: number;
    failed?: number;
  };
  const statsLine = lastRun ? t.syncStats(stats) : '';

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ['sources'] });

  const syncMutation = useMutation({
    mutationFn: () => api.syncSource(source.id),
    onSuccess: () => {
      invalidate();
      void queryClient.invalidateQueries({ queryKey: ['sources', source.id, 'runs'] });
      toast({ title: t.syncStarted, variant: 'success' });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'sync_in_progress') {
        toast({ title: t.syncAlreadyRunning });
        return;
      }
      toast({ title: errorMessage(error), variant: 'danger' });
    },
  });

  const statusMutation = useMutation({
    mutationFn: (next: 'active' | 'paused') => api.updateSource(source.id, { status: next }),
    onSuccess: (_data, next) => {
      invalidate();
      toast({ title: next === 'paused' ? t.sourcePaused : t.sourceResumed, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const paused = source.status === 'paused';

  return (
    <li className="flex flex-col gap-3 px-4 py-4">
      <div className="flex flex-wrap items-start gap-3">
        <ConnectorIcon slug={source.connector_slug} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <p className="truncate text-sm font-medium text-text-primary">{source.name}</p>
            <Badge tone={sourceStatusTone[source.status]}>{t.sourceStatus[source.status]}</Badge>
            {syncing && <Badge tone="accent">{t.syncing}</Badge>}
          </div>
          <p className="mt-0.5 truncate text-xs text-text-secondary">
            {t.connectorNames[source.connector_slug] ?? source.connector_slug} ·{' '}
            {source.collection.name}
          </p>
          <p className="mt-1 text-xs text-text-muted">
            {lastRunAt
              ? t.lastSync(formatDate(lastRunAt))
              : t.neverSynced}
            {statsLine ? ` — ${statsLine}` : ''}
          </p>
          {source.cursor_summary && (
            <p className="mt-0.5 text-xs text-text-muted">{source.cursor_summary}</p>
          )}
        </div>

        {isAdmin && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                aria-label={t.sourceMenu(source.name)}
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-text-primary"
              >
                <DotsIcon />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuItem
                onSelect={() => syncMutation.mutate()}
                disabled={syncMutation.isPending}
              >
                <RefreshIcon size={14} />
                {t.syncNow}
              </DropdownMenuItem>
              <DropdownMenuItem
                onSelect={() => statusMutation.mutate(paused ? 'active' : 'paused')}
                disabled={statusMutation.isPending}
              >
                {paused ? <PlayIcon size={14} /> : <PauseIcon size={14} />}
                {paused ? t.resume : t.pause}
              </DropdownMenuItem>
              <DropdownMenuItem onSelect={() => onEdit(source)}>{t.editSource}</DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem danger onSelect={() => onDelete(source)}>
                {t.deleteSource}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>

      {isAdmin && authorizeUrl && (
        <GdriveAuthorizeCard source={source} authorizeUrl={authorizeUrl} />
      )}

      <div className="flex flex-col gap-2">
        <button
          type="button"
          onClick={() => setRunsOpen((v) => !v)}
          aria-expanded={runsOpen}
          className="inline-flex w-fit items-center gap-1.5 text-xs font-medium text-text-secondary transition-colors duration-150 hover:text-text-primary"
        >
          <ChevronDownIcon
            size={14}
            className={runsOpen ? 'rotate-180 transition-transform' : 'transition-transform'}
          />
          {t.runsToggle}
        </button>
        {runsOpen && <SourceRuns sourceId={source.id} />}
      </div>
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

function SourcesSection({ isAdmin, onAdd }: { isAdmin: boolean; onAdd: () => void }) {
  const [editTarget, setEditTarget] = useState<SourceOut | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<SourceOut | null>(null);
  const queryClient = useQueryClient();

  const sourcesQuery = useQuery({
    queryKey: ['sources'],
    queryFn: () => api.listSources(),
    // Rafraîchit tant qu'une source est en cours de synchronisation (même
    // cadence que la file d'ingestion), pour refléter la fin des runs.
    refetchInterval: (query) =>
      (query.state.data ?? []).some(isSyncing) ? INGEST_POLL_INTERVAL_MS : false,
  });

  // Les connecteurs fournissent le schéma de configuration pour l'édition.
  const connectorsQuery = useQuery({
    queryKey: ['connectors'],
    queryFn: () => api.listConnectors(),
    enabled: isAdmin,
  });

  const connectorBySlug = useMemo(() => {
    const map = new Map<string, ConnectorOut>();
    for (const c of connectorsQuery.data ?? []) map.set(c.slug, c);
    return map;
  }, [connectorsQuery.data]);

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteSource(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['sources'] });
      setDeleteTarget(null);
      toast({ title: t.sourceDeleted, variant: 'success' });
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const sources = sourcesQuery.data ?? [];

  return (
    <section aria-labelledby="sources-title" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="sources-title" className="text-lg font-semibold text-text-primary">
          {t.sourcesTitle}
        </h2>
        {isAdmin && sources.length > 0 && (
          <Button size="sm" onClick={onAdd}>
            <PlusIcon size={14} />
            {t.addSource}
          </Button>
        )}
      </div>

      {sourcesQuery.isPending ? (
        <div
          role="status"
          aria-label={strings.common.loading}
          className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1"
        >
          {[0, 1].map((index) => (
            <div key={index} className="px-4 py-4">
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
          description={isAdmin ? t.sourcesEmptyDescriptionAdmin : t.sourcesEmptyDescriptionReader}
          action={
            isAdmin ? (
              <Button onClick={onAdd}>
                <PlusIcon size={14} />
                {t.addSource}
              </Button>
            ) : undefined
          }
        />
      ) : (
        <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
          {sources.map((source) => (
            <SourceCard
              key={source.id}
              source={source}
              isAdmin={isAdmin}
              onEdit={setEditTarget}
              onDelete={setDeleteTarget}
            />
          ))}
        </ul>
      )}

      {isAdmin && editTarget && (
        <EditSourceDialog
          source={editTarget}
          connector={connectorBySlug.get(editTarget.connector_slug)}
          onClose={() => setEditTarget(null)}
        />
      )}

      {isAdmin && deleteTarget && (
        <Dialog open onOpenChange={(open) => !open && setDeleteTarget(null)}>
          <DialogContent>
            <DialogTitle>{t.deleteSourceTitle}</DialogTitle>
            <DialogDescription>{t.deleteSourceConfirm(deleteTarget.name)}</DialogDescription>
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
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

export function ConnectorsPage() {
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === 'admin';
  const [addOpen, setAddOpen] = useState(false);

  return (
    <>
      <PageHeader
        title={t.title}
        description={t.description}
        actions={
          isAdmin ? (
            <Button onClick={() => setAddOpen(true)}>
              <PlusIcon size={14} />
              {t.addSource}
            </Button>
          ) : undefined
        }
      />
      <div className="flex flex-col gap-8">
        <QueueSection />
        <SourcesSection isAdmin={isAdmin} onAdd={() => setAddOpen(true)} />
      </div>

      {isAdmin && addOpen && <AddSourceDialog onClose={() => setAddOpen(false)} />}
    </>
  );
}
