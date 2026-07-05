import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';
import { Spinner } from '../../../components/ui/Spinner';
import { api } from '../../../lib/api';
import { cn } from '../../../lib/cn';
import { formatTimecode } from '../../../lib/format';
import { strings } from '../../../lib/strings';
import type { CitationOut, TranscriptSegment } from '../../../lib/types';

const t = strings.viewer;

/** Un segment est « cité » s'il chevauche l'intervalle [t0,t1] de la citation. */
function isCited(segment: TranscriptSegment, citation: CitationOut): boolean {
  if (citation.chunk_id && segment.chunk_id === citation.chunk_id) return true;
  if (citation.t0 == null) return false;
  const end = citation.t1 ?? citation.t0;
  return segment.t0 <= end && segment.t1 >= citation.t0;
}

/**
 * Visionneuse de transcript audio/vidéo (US4). Liste les segments avec leur timecode,
 * met en évidence ceux qui recoupent le passage cité et scrolle jusqu'au premier.
 */
export function TranscriptViewer({ citation }: { citation: CitationOut }) {
  const citedRef = useRef<HTMLLIElement>(null);

  const query = useQuery({
    queryKey: ['transcript', citation.document_id, citation.version_no],
    queryFn: () => api.getTranscript(citation.document_id, citation.version_no),
  });

  const segments = query.data?.segments ?? [];

  useEffect(() => {
    if (query.isSuccess) {
      requestAnimationFrame(() => {
        citedRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      });
    }
  }, [query.isSuccess, citation.chunk_id]);

  if (query.isPending) {
    return (
      <div className="flex h-full items-center justify-center gap-2 text-text-muted">
        <Spinner size="sm" />
        {t.loading}
      </div>
    );
  }

  if (query.isError) {
    return (
      <div className="flex h-full items-center justify-center px-6 text-center text-sm text-danger">
        {t.loadError}
      </div>
    );
  }

  if (segments.length === 0) {
    return (
      <div className="flex h-full items-center justify-center px-6 text-center text-sm text-text-muted">
        {t.transcriptEmpty}
      </div>
    );
  }

  let firstCitedAssigned = false;

  return (
    <div className="h-full overflow-y-auto p-4">
      <ol className="flex flex-col gap-1">
        {segments.map((segment, index) => {
          const cited = isCited(segment, citation);
          const assignRef = cited && !firstCitedAssigned;
          if (assignRef) firstCitedAssigned = true;
          return (
            <li
              key={`${segment.t0}-${index}`}
              ref={assignRef ? citedRef : undefined}
              aria-current={cited ? 'true' : undefined}
              className={cn(
                'flex gap-3 rounded-sm px-3 py-2 text-base transition-colors duration-150',
                cited ? 'bg-warning-soft/60 ring-1 ring-warning/40' : 'hover:bg-surface-2',
              )}
            >
              <span className="shrink-0 pt-0.5 font-mono text-xs tabular-nums text-text-muted">
                {formatTimecode(segment.t0)}
              </span>
              <span className={cn('flex-1', cited ? 'text-text-primary' : 'text-text-secondary')}>
                {segment.text}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
