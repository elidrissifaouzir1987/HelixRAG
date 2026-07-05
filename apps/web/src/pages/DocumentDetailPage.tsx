import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { DocTypeIcon } from '../components/DocTypeIcon';
import { ArrowLeftIcon } from '../components/icons';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { Skeleton } from '../components/ui/Skeleton';
import { api } from '../lib/api';
import { cn } from '../lib/cn';
import { formatDate, formatTimecode } from '../lib/format';
import { strings } from '../lib/strings';
import type { ChunkOut, DocumentDetailOut } from '../lib/types';

const t = strings.document;

const PAGE_SIZE = 20;

/* ------------------------------------------------------------------ */
/* Métadonnées                                                         */
/* ------------------------------------------------------------------ */

function MetaRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs font-medium uppercase tracking-wider text-text-muted">{label}</dt>
      <dd className="text-sm text-text-primary">{value}</dd>
    </div>
  );
}

function DetailHeader({ document }: { document: DocumentDetailOut }) {
  return (
    <div className="flex items-start gap-4">
      <DocTypeIcon docType={document.doc_type} size={20} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight text-text-primary">
            {document.title}
          </h1>
          {document.status === 'removed' && <Badge tone="warning">{t.statusRemoved}</Badge>}
        </div>
        <p className="mt-1 text-base text-text-secondary">
          {strings.docTypes[document.doc_type]} · {document.collection.name}
        </p>
      </div>
    </div>
  );
}

function MetaSection({ document }: { document: DocumentDetailOut }) {
  return (
    <section aria-labelledby="doc-meta-title" className="flex flex-col gap-3">
      <h2 id="doc-meta-title" className="text-lg font-semibold text-text-primary">
        {t.metaTitle}
      </h2>
      <dl className="grid grid-cols-2 gap-4 rounded-lg border border-border bg-surface-1 p-4 sm:grid-cols-3">
        <MetaRow label={t.typeLabel} value={strings.docTypes[document.doc_type]} />
        <MetaRow label={t.collectionLabel} value={document.collection.name} />
        <MetaRow
          label={t.statusLabel}
          value={document.status === 'removed' ? t.statusRemoved : t.statusActive}
        />
        <MetaRow label={t.createdLabel} value={formatDate(document.created_at)} />
        <MetaRow label={t.updatedLabel} value={formatDate(document.updated_at)} />
      </dl>
    </section>
  );
}

function LocationsSection({ document }: { document: DocumentDetailOut }) {
  return (
    <section aria-labelledby="doc-locations-title" className="flex flex-col gap-3">
      <h2 id="doc-locations-title" className="text-lg font-semibold text-text-primary">
        {t.locationsTitle}
      </h2>
      {document.locations.length === 0 ? (
        <p className="text-sm text-text-muted">{t.noLocations}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
          {document.locations.map((location) => (
            <li
              key={`${location.connector_slug}-${location.path}`}
              className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 py-3"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-text-primary">
                  {location.source_name}
                </p>
                <p className="truncate text-xs text-text-secondary">{location.path}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <Badge tone="neutral">
                  {strings.connectors.connectorNames[location.connector_slug] ??
                    location.connector_slug}
                </Badge>
                <span className="text-xs text-text-muted">{t.lastSeen(formatDate(location.last_seen_at))}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function VersionsSection({ document }: { document: DocumentDetailOut }) {
  return (
    <section aria-labelledby="doc-versions-title" className="flex flex-col gap-3">
      <h2 id="doc-versions-title" className="text-lg font-semibold text-text-primary">
        {t.versionsTitle}
      </h2>
      <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
        {document.versions.map((version) => (
          <li
            key={version.version_no}
            className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 py-3"
          >
            <div className="flex items-center gap-2">
              <span className="text-sm font-medium text-text-primary">
                {t.versionItem(version.version_no)}
              </span>
              {version.is_current && <Badge tone="accent">{t.currentVersion}</Badge>}
            </div>
            <div className="flex items-center gap-3">
              <code className="font-mono text-xs text-text-muted">
                {version.content_hash.slice(0, 12)}
              </code>
              <span className="text-xs text-text-muted">{formatDate(version.created_at)}</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Passages (chunks)                                                   */
/* ------------------------------------------------------------------ */

const CLAMP_LENGTH = 320;

function ChunkAnchor({ chunk }: { chunk: ChunkOut }) {
  const parts: string[] = [];
  if (chunk.section_path.length > 0) {
    parts.push(chunk.section_path.join(' › '));
  }
  if (chunk.page !== null) {
    parts.push(t.pageLabel(chunk.page));
  }
  const hasTimecode = chunk.t0 !== null;
  const timecode = hasTimecode
    ? chunk.t1 !== null && chunk.t1 !== chunk.t0
      ? `${formatTimecode(chunk.t0 as number)} – ${formatTimecode(chunk.t1)}`
      : formatTimecode(chunk.t0 as number)
    : null;

  if (parts.length === 0 && !timecode) return null;

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-text-muted">
      {parts.length > 0 && <span className="truncate">{parts.join(' · ')}</span>}
      {timecode && (
        <span className="rounded-sm bg-surface-2 px-1.5 py-0.5 font-mono text-text-secondary">
          {timecode}
        </span>
      )}
    </div>
  );
}

function ChunkCard({ chunk }: { chunk: ChunkOut }) {
  const [expanded, setExpanded] = useState(false);
  const isLong = chunk.text.length > CLAMP_LENGTH;
  const shown = expanded || !isLong ? chunk.text : `${chunk.text.slice(0, CLAMP_LENGTH)}…`;

  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border bg-surface-1 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">{t.chunkKinds[chunk.kind] ?? chunk.kind}</Badge>
        {chunk.is_duplicate && <Badge tone="warning">{t.duplicate}</Badge>}
        {chunk.lang && (
          <span className="text-xs uppercase tracking-wide text-text-muted">{chunk.lang}</span>
        )}
        <div className="ml-auto">
          <ChunkAnchor chunk={chunk} />
        </div>
      </div>

      <p
        className={cn(
          'whitespace-pre-wrap text-sm text-text-secondary',
          chunk.kind === 'code' && 'font-mono',
        )}
      >
        {shown}
      </p>

      {isLong && (
        <button
          type="button"
          onClick={() => setExpanded((value) => !value)}
          aria-expanded={expanded}
          className="self-start text-xs font-medium text-accent underline underline-offset-2 hover:no-underline"
        >
          {expanded ? t.seeLess : t.seeMore}
        </button>
      )}

      {chunk.summary && (
        <p className="border-l-2 border-accent/40 pl-3 text-xs text-text-muted">{chunk.summary}</p>
      )}

      {chunk.entities.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {chunk.entities.map((entity) => (
            <Badge key={`${entity.kind}-${entity.name}`} tone="accent">
              {entity.name}
            </Badge>
          ))}
        </div>
      )}
    </li>
  );
}

function ChunksSection({ documentId }: { documentId: string }) {
  const chunksQuery = useInfiniteQuery({
    queryKey: ['document-chunks', documentId],
    queryFn: ({ pageParam }) =>
      api.listChunks(documentId, { limit: PAGE_SIZE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) => {
      const loaded = allPages.reduce((count, page) => count + page.items.length, 0);
      return loaded < lastPage.total ? loaded : undefined;
    },
  });

  const chunks = chunksQuery.data?.pages.flatMap((page) => page.items) ?? [];
  const total = chunksQuery.data?.pages[0]?.total ?? 0;

  return (
    <section aria-labelledby="doc-chunks-title" className="flex flex-col gap-3">
      <div className="flex items-baseline gap-2">
        <h2 id="doc-chunks-title" className="text-lg font-semibold text-text-primary">
          {t.chunksTitle}
        </h2>
        {total > 0 && <span className="text-sm text-text-muted">{t.chunksCount(total)}</span>}
      </div>

      {chunksQuery.isPending ? (
        <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-3">
          {[0, 1, 2].map((index) => (
            <div key={index} className="flex flex-col gap-2 rounded-lg border border-border bg-surface-1 p-4">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="h-3 w-full" />
              <Skeleton className="h-3 w-4/5" />
            </div>
          ))}
        </div>
      ) : chunksQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="text-base text-danger">{t.chunksLoadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void chunksQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : chunks.length === 0 ? (
        <p className="text-sm text-text-muted">{t.noChunks}</p>
      ) : (
        <>
          <ul className="flex flex-col gap-3">
            {chunks.map((chunk) => (
              <ChunkCard key={chunk.id} chunk={chunk} />
            ))}
          </ul>
          {chunksQuery.hasNextPage && (
            <div className="flex justify-center">
              <Button
                variant="ghost"
                onClick={() => void chunksQuery.fetchNextPage()}
                loading={chunksQuery.isFetchingNextPage}
              >
                {strings.library.loadMore}
              </Button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

export function DocumentDetailPage() {
  const { id = '' } = useParams<{ id: string }>();

  const documentQuery = useQuery({
    queryKey: ['document', id],
    queryFn: () => api.getDocument(id),
    enabled: id !== '',
  });

  return (
    <div className="flex flex-col gap-8">
      <Link
        to="/library"
        className="inline-flex items-center gap-1.5 self-start text-sm text-text-secondary hover:text-accent"
      >
        <ArrowLeftIcon size={14} />
        {t.back}
      </Link>

      {documentQuery.isPending ? (
        <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-6">
          <div className="flex items-start gap-4">
            <Skeleton className="size-9 rounded-md" />
            <div className="flex flex-1 flex-col gap-2">
              <Skeleton className="h-6 w-72" />
              <Skeleton className="h-4 w-48" />
            </div>
          </div>
          <Skeleton className="h-28 w-full rounded-lg" />
        </div>
      ) : documentQuery.isError ? (
        <EmptyState
          title={t.loadError}
          action={
            <Button variant="ghost" onClick={() => void documentQuery.refetch()}>
              {strings.common.retry}
            </Button>
          }
        />
      ) : (
        <>
          <DetailHeader document={documentQuery.data} />
          <MetaSection document={documentQuery.data} />
          <LocationsSection document={documentQuery.data} />
          <VersionsSection document={documentQuery.data} />
          <ChunksSection documentId={documentQuery.data.id} />
        </>
      )}
    </div>
  );
}
