import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowLeftIcon } from '../../components/icons';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { DocTypeIcon } from '../../components/DocTypeIcon';
import { Skeleton } from '../../components/ui/Skeleton';
import { api } from '../../lib/api';
import { strings } from '../../lib/strings';

const t = strings.graph;

/**
 * Documents liés à un document (US2, FR-006) : triés serveur par force du lien,
 * avec l'explication de chaque lien (entités partagées, version, co-mentions).
 */
export function RelatedView({
  documentId,
  onBack,
}: {
  documentId: string;
  onBack: () => void;
}) {
  const query = useQuery({
    queryKey: ['document-related', documentId],
    queryFn: () => api.getRelated(documentId),
  });

  return (
    <div className="flex flex-col gap-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 self-start text-sm text-text-secondary hover:text-accent"
      >
        <ArrowLeftIcon size={14} />
        {t.relatedBack}
      </button>

      <h3 className="text-lg font-semibold text-text-primary">{t.relatedTitle}</h3>

      {query.isPending ? (
        <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-3">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      ) : query.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-4 py-3">
          <p className="text-sm text-danger">{t.relatedLoadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void query.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : query.data.items.length === 0 ? (
        <p className="text-sm text-text-muted">{t.relatedEmpty}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {query.data.items.map(({ document, strength, reasons }) => (
            <li
              key={document.id}
              className="flex flex-col gap-2 rounded-lg border border-border bg-surface-1 p-4"
            >
              <div className="flex items-start gap-3">
                <DocTypeIcon docType={document.doc_type} />
                <div className="min-w-0 flex-1">
                  <Link
                    to={`/library/${document.id}`}
                    className="text-sm font-medium text-text-primary hover:text-accent hover:underline"
                  >
                    {document.title}
                  </Link>
                  <p className="text-xs text-text-muted">{t.relatedStrength(strength)}</p>
                </div>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {reasons.map((reason, index) => (
                  <Badge key={`${reason.type}-${index}`} tone="neutral">
                    {t.relatedReasons[reason.type] ?? reason.type} · {reason.detail}
                  </Badge>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
