import type { IngestJobOut } from './types';

/**
 * Logique partagée de la file d'ingestion (Bibliothèque + Connecteurs).
 * Le polling (2 s) n'a lieu QUE tant qu'il existe des jobs actifs.
 */

export const INGEST_POLL_INTERVAL_MS = 2000;

/** Clé de query partagée : les deux pages lisent le même cache. */
export const ingestJobsQueryKey = ['ingest-jobs'] as const;

/** Un job est actif tant qu'il est en attente ou en cours. */
export function isActiveJob(job: IngestJobOut): boolean {
  return job.status === 'pending' || job.status === 'running';
}

/**
 * Intervalle de refetch conditionnel pour TanStack Query :
 * 2000 ms s'il reste des jobs actifs, sinon `false` (aucun polling).
 */
export function jobsRefetchInterval(jobs: IngestJobOut[] | undefined): number | false {
  return jobs?.some(isActiveJob) ? INGEST_POLL_INTERVAL_MS : false;
}
