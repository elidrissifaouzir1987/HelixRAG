import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowLeftIcon } from '../../components/icons';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Skeleton } from '../../components/ui/Skeleton';
import { api } from '../../lib/api';
import { formatDate, formatTimecode } from '../../lib/format';
import { strings } from '../../lib/strings';

const t = strings.graph;

/**
 * Chronologie d'une entité (US2, FR-004) : entrées datées groupées par document,
 * chaque passage cliquable vers la Bibliothèque au bon ancrage.
 */
export function TimelineView({
  entityId,
  onBack,
}: {
  entityId: string;
  onBack: () => void;
}) {
  const query = useQuery({
    queryKey: ['entity-timeline', entityId],
    queryFn: () => api.getEntityTimeline(entityId),
  });

  return (
    <div className="flex flex-col gap-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 self-start text-sm text-text-secondary hover:text-accent"
      >
        <ArrowLeftIcon size={14} />
        {t.timelineBack}
      </button>

      <h3 className="text-lg font-semibold text-text-primary">{t.timelineTitle}</h3>

      {query.isPending ? (
        <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-3">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      ) : query.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-4 py-3">
          <p className="text-sm text-danger">{t.timelineLoadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void query.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : query.data.items.length === 0 ? (
        <p className="text-sm text-text-muted">{t.timelineEmpty}</p>
      ) : (
        <ol className="flex flex-col gap-3 border-l border-border pl-4">
          {query.data.items.map((item, index) => (
            <li key={`${item.document.id}-${index}`} className="relative flex flex-col gap-2">
              <span
                aria-hidden="true"
                className="absolute -left-[1.3rem] top-1 size-2 rounded-full bg-accent"
              />
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-medium text-text-primary">
                  {formatDate(item.date)}
                </span>
                <Badge tone={item.date_source === 'source' ? 'accent' : 'neutral'}>
                  {item.date_source === 'source' ? t.dateSourceSource : t.dateSourceIngestion}
                </Badge>
              </div>
              <Link
                to={`/library/${item.document.id}`}
                className="text-sm font-medium text-text-primary hover:text-accent hover:underline"
              >
                {item.document.title}
              </Link>
              <ul className="flex flex-col gap-1.5">
                {item.passages.map((passage) => {
                  const anchor: string[] = [];
                  if (passage.section_path && passage.section_path.length > 0) {
                    anchor.push(passage.section_path.join(' › '));
                  }
                  if (passage.page != null) anchor.push(`Page ${passage.page}`);
                  if (passage.t0 != null) anchor.push(formatTimecode(passage.t0));
                  return (
                    <li key={passage.chunk_id}>
                      <Link
                        to={`/library/${item.document.id}`}
                        aria-label={t.timelinePassageOpen}
                        className="block rounded-md border border-border bg-surface-1 px-3 py-2 transition-colors hover:border-border-strong hover:bg-surface-2"
                      >
                        <p className="line-clamp-2 text-sm text-text-secondary">
                          {passage.snippet}
                        </p>
                        {anchor.length > 0 && (
                          <p className="mt-1 text-xs text-text-muted">{anchor.join(' · ')}</p>
                        )}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
