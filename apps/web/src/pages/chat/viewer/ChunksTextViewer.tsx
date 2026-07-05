import { useEffect, useRef, useState } from 'react';
import { Spinner } from '../../../components/ui/Spinner';
import { api } from '../../../lib/api';
import { cn } from '../../../lib/cn';
import { errorMessage } from '../../../lib/errors';
import { formatTimecode } from '../../../lib/format';
import { strings } from '../../../lib/strings';
import type { ChunkOut, CitationOut } from '../../../lib/types';

const t = strings.viewer;

/**
 * Visionneuse « passages extraits » — pour les documents dont le fichier brut n'est
 * pas lisible en texte (Office : docx/pptx/xlsx = binaires zip ; images). On affiche
 * la vue texte ancrée issue de l'ingestion : tous les passages du document, avec le
 * passage cité surligné et scrollé au centre.
 */
export function ChunksTextViewer({ citation }: { citation: CitationOut }) {
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState<string | null>(null);
  const [chunks, setChunks] = useState<ChunkOut[]>([]);
  const citedRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    async function run() {
      setStatus('loading');
      setError(null);
      try {
        const page = await api.listChunks(citation.document_id!, { limit: 200 });
        if (cancelled) return;
        setChunks(page.items);
        setStatus('ready');
      } catch (err) {
        if (cancelled) return;
        setError(errorMessage(err));
        setStatus('error');
      }
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [citation.document_id]);

  useEffect(() => {
    if (status === 'ready' && citedRef.current) {
      requestAnimationFrame(() => {
        citedRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      });
    }
  }, [status]);

  if (status === 'loading') {
    return (
      <div className="flex h-full items-center justify-center gap-2 text-text-muted">
        <Spinner size="sm" />
        {t.loading}
      </div>
    );
  }
  if (status === 'error') {
    return (
      <div className="flex h-full items-center justify-center p-6 text-sm text-danger">
        {error ?? t.loadError}
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto p-4">
      <ol className="space-y-3">
        {chunks.map((chunk) => {
          const cited = chunk.id === citation.chunk_id;
          const anchor =
            chunk.page != null
              ? t.pageShort(chunk.page)
              : chunk.t0 != null
                ? formatTimecode(chunk.t0)
                : chunk.section_path.join(' › ');
          return (
            <li key={chunk.id}>
              <div
                ref={cited ? citedRef : undefined}
                className={cn(
                  'rounded-md border p-3 transition-colors duration-150',
                  cited
                    ? 'border-accent bg-accent-soft/40 ring-1 ring-accent/40'
                    : 'border-border bg-surface-1',
                )}
              >
                <p className="mb-1.5 flex items-center gap-2 text-xs text-text-muted">
                  {cited && (
                    <span className="rounded-sm bg-accent px-1.5 py-0.5 font-medium text-on-accent">
                      {t.citedPassage}
                    </span>
                  )}
                  {anchor && <span>{anchor}</span>}
                </p>
                <p className="whitespace-pre-wrap text-sm leading-relaxed text-text-primary">
                  {chunk.text}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
