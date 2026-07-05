import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import type { ChangeEvent, DragEvent, FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { DocTypeIcon } from '../components/DocTypeIcon';
import { PlusIcon, UploadIcon, XIcon } from '../components/icons';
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
import { EmptyState } from '../components/ui/EmptyState';
import { Field } from '../components/ui/Field';
import { Input } from '../components/ui/Input';
import { Select } from '../components/ui/Select';
import { Skeleton } from '../components/ui/Skeleton';
import { toast } from '../components/ui/Toaster';
import { api } from '../lib/api';
import { cn } from '../lib/cn';
import { errorMessage } from '../lib/errors';
import { formatDate } from '../lib/format';
import { ingestJobsQueryKey, isActiveJob, jobsRefetchInterval } from '../lib/ingest';
import { strings } from '../lib/strings';
import type { DocType, DocumentStatus } from '../lib/types';

const t = strings.library;

const PAGE_SIZE = 25;

/** Formats acceptés à l'entrée (FR-001) — le serveur reste juge en dernier ressort. */
const ACCEPTED_FORMATS =
  '.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.md,.markdown,.txt,' +
  '.png,.jpg,.jpeg,.webp,.mp3,.wav,.m4a,.mp4,.mkv,.webm';

const DOC_TYPES: DocType[] = ['pdf', 'office', 'text', 'image', 'audio', 'video', 'code'];

/* ------------------------------------------------------------------ */
/* Dialog d'import                                                     */
/* ------------------------------------------------------------------ */

function UploadDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [collectionId, setCollectionId] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [dragOver, setDragOver] = useState(false);

  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
    enabled: open,
  });

  const uploadMutation = useMutation({
    mutationFn: ({ collection, selected }: { collection: string; selected: File[] }) =>
      api.uploadFiles(collection, selected),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ingestJobsQueryKey });
      void queryClient.invalidateQueries({ queryKey: ['documents'] });
      toast({ title: t.uploadSuccess(result.jobs.length), variant: 'success' });
      setFiles([]);
      onOpenChange(false);
    },
    onError: (error) => toast({ title: errorMessage(error), variant: 'danger' }),
  });

  const addFiles = (incoming: FileList | File[]) => {
    setFiles((current) => {
      const next = [...current];
      for (const file of Array.from(incoming)) {
        if (!next.some((f) => f.name === file.name && f.size === file.size)) {
          next.push(file);
        }
      }
      return next;
    });
  };

  const handleDrop = (event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    setDragOver(false);
    if (event.dataTransfer.files.length > 0) addFiles(event.dataTransfer.files);
  };

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    if (event.target.files) addFiles(event.target.files);
    // Permet de re-sélectionner le même fichier après retrait.
    event.target.value = '';
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (uploadMutation.isPending || !collectionId || files.length === 0) return;
    uploadMutation.mutate({ collection: collectionId, selected: files });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogTitle>{t.importTitle}</DialogTitle>
        <DialogDescription>{t.importDescription}</DialogDescription>

        <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
          <Field label={t.collectionLabel}>
            <Select
              value={collectionId}
              onChange={(event) => setCollectionId(event.target.value)}
              required
            >
              <option value="">{t.selectCollection}</option>
              {(collectionsQuery.data ?? []).map((collection) => (
                <option key={collection.id} value={collection.id}>
                  {collection.name}
                </option>
              ))}
            </Select>
          </Field>

          <div
            onDragOver={(event) => {
              event.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
          >
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className={cn(
                'flex w-full flex-col items-center gap-2 rounded-md border border-dashed px-4 py-8 text-center',
                'transition-colors duration-150',
                dragOver
                  ? 'border-accent bg-accent-soft'
                  : 'border-border hover:border-border-strong hover:bg-surface-2',
              )}
            >
              <UploadIcon size={20} className="text-accent" />
              <span className="text-base font-medium text-text-primary">{t.dropzoneLabel}</span>
              <span className="text-sm text-text-muted">{t.dropzoneHint}</span>
            </button>
            <input
              ref={inputRef}
              type="file"
              multiple
              accept={ACCEPTED_FORMATS}
              onChange={handleInputChange}
              className="sr-only"
              aria-label={t.dropzoneLabel}
              tabIndex={-1}
            />
          </div>

          {files.length > 0 && (
            <div className="flex flex-col gap-1.5">
              <p className="text-sm font-medium text-text-secondary">{t.fileCount(files.length)}</p>
              <ul className="flex max-h-40 flex-col gap-1 overflow-y-auto">
                {files.map((file) => (
                  <li
                    key={`${file.name}-${file.size}`}
                    className="flex items-center gap-2 rounded-sm bg-surface-2 px-2.5 py-1.5"
                  >
                    <span className="min-w-0 flex-1 truncate text-sm text-text-primary">
                      {file.name}
                    </span>
                    <button
                      type="button"
                      aria-label={t.removeFile(file.name)}
                      onClick={() => setFiles((current) => current.filter((f) => f !== file))}
                      className="inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-danger-soft hover:text-danger"
                    >
                      <XIcon size={12} />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <DialogFooter>
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              {strings.common.cancel}
            </Button>
            <Button
              type="submit"
              loading={uploadMutation.isPending}
              disabled={!collectionId || files.length === 0}
            >
              {t.submitImport}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

export function LibraryPage() {
  const [uploadOpen, setUploadOpen] = useState(false);

  // Filtres
  const [docType, setDocType] = useState('');
  const [collectionId, setCollectionId] = useState('');
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const [q, setQ] = useState('');

  // Recherche titre avec debounce 300 ms.
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(search.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [search]);

  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
  });

  const documentsQuery = useInfiniteQuery({
    queryKey: ['documents', { docType, collectionId, status, q }],
    queryFn: ({ pageParam }) =>
      api.listDocuments({
        doc_type: (docType || undefined) as DocType | undefined,
        collection_id: collectionId || undefined,
        status: (status || undefined) as DocumentStatus | undefined,
        q: q || undefined,
        limit: PAGE_SIZE,
        offset: pageParam,
      }),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) => {
      const loaded = allPages.reduce((count, page) => count + page.items.length, 0);
      return loaded < lastPage.total ? loaded : undefined;
    },
  });

  // File d'ingestion partagée avec /connectors : polling uniquement si jobs actifs.
  const jobsQuery = useQuery({
    queryKey: ingestJobsQueryKey,
    queryFn: () => api.listIngestJobs(),
    refetchInterval: (query) => jobsRefetchInterval(query.state.data),
  });
  const activeJobsCount = (jobsQuery.data ?? []).filter(isActiveJob).length;

  const documents = documentsQuery.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <>
      <PageHeader
        title={t.title}
        description={t.description}
        actions={
          <Button onClick={() => setUploadOpen(true)}>
            <PlusIcon size={14} />
            {t.importCta}
          </Button>
        }
      />

      {activeJobsCount > 0 && (
        <div className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md border border-border bg-accent-soft px-4 py-2.5">
          <span className="text-sm font-medium text-accent">
            {t.ingestingBanner(activeJobsCount)}
          </span>
          <Link
            to="/connectors"
            className="text-sm text-accent underline underline-offset-2 hover:no-underline"
          >
            {t.viewQueue}
          </Link>
        </div>
      )}

      <div className="mb-5 flex flex-wrap items-center gap-2">
        <Input
          type="search"
          aria-label={t.searchLabel}
          placeholder={t.searchPlaceholder}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className="w-56 flex-none"
        />
        <Select
          aria-label={t.filterType}
          value={docType}
          onChange={(event) => setDocType(event.target.value)}
          className="w-44 flex-none"
        >
          <option value="">{t.allTypes}</option>
          {DOC_TYPES.map((type) => (
            <option key={type} value={type}>
              {strings.docTypes[type]}
            </option>
          ))}
        </Select>
        <Select
          aria-label={t.filterCollection}
          value={collectionId}
          onChange={(event) => setCollectionId(event.target.value)}
          className="w-52 flex-none"
        >
          <option value="">{t.allCollections}</option>
          {(collectionsQuery.data ?? []).map((collection) => (
            <option key={collection.id} value={collection.id}>
              {collection.name}
            </option>
          ))}
        </Select>
        <Select
          aria-label={t.filterStatus}
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="w-40 flex-none"
        >
          <option value="">{t.allStatuses}</option>
          <option value="active">{t.statusActive}</option>
          <option value="removed">{t.statusRemoved}</option>
        </Select>
      </div>

      {documentsQuery.isPending ? (
        <div
          role="status"
          aria-label={strings.common.loading}
          className="flex flex-col gap-px overflow-hidden rounded-lg border border-border bg-surface-1"
        >
          {[0, 1, 2, 3].map((index) => (
            <div key={index} className="flex items-center gap-4 px-5 py-4">
              <Skeleton className="size-9 rounded-md" />
              <div className="flex flex-1 flex-col gap-2">
                <Skeleton className="h-4 w-64" />
                <Skeleton className="h-3 w-40" />
              </div>
              <Skeleton className="h-3 w-24" />
            </div>
          ))}
        </div>
      ) : documentsQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-5 py-4">
          <p className="text-base text-danger">{t.loadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void documentsQuery.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : documents.length === 0 ? (
        <EmptyState
          title={t.emptyTitle}
          description={t.emptyDescription}
          action={
            <Button onClick={() => setUploadOpen(true)}>
              <PlusIcon size={14} />
              {t.importCta}
            </Button>
          }
        />
      ) : (
        <>
          <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
            {documents.map((document) => (
              <li key={document.id} className="flex items-center gap-4 px-5 py-4">
                <DocTypeIcon docType={document.doc_type} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/library/${document.id}`}
                      className="truncate text-base font-medium text-text-primary hover:text-accent hover:underline"
                    >
                      {document.title}
                    </Link>
                    {document.status === 'removed' && (
                      <Badge tone="warning">{t.statusRemoved}</Badge>
                    )}
                  </div>
                  <p className="truncate text-sm text-text-secondary">
                    {strings.docTypes[document.doc_type]} · {document.collection.name} ·{' '}
                    {t.locationsCount(document.locations_count)}
                  </p>
                </div>
                <div className="hidden shrink-0 flex-col items-end gap-0.5 sm:flex">
                  <span className="text-sm text-text-secondary">
                    {t.versionLabel(document.current_version_no)}
                  </span>
                  <span className="text-xs text-text-muted">
                    {t.addedOn(formatDate(document.created_at))}
                  </span>
                </div>
              </li>
            ))}
          </ul>
          {documentsQuery.hasNextPage && (
            <div className="mt-4 flex justify-center">
              <Button
                variant="ghost"
                onClick={() => void documentsQuery.fetchNextPage()}
                loading={documentsQuery.isFetchingNextPage}
              >
                {t.loadMore}
              </Button>
            </div>
          )}
        </>
      )}

      {uploadOpen && <UploadDialog open onOpenChange={(open) => !open && setUploadOpen(false)} />}
    </>
  );
}
