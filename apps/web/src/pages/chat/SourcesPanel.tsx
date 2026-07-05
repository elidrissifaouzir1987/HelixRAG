import { forwardRef } from 'react';
import { DocTypeIcon } from '../../components/DocTypeIcon';
import { ExternalLinkIcon } from '../../components/icons';
import { cn } from '../../lib/cn';
import { formatTimecode } from '../../lib/format';
import { strings } from '../../lib/strings';
import type { CitationOut } from '../../lib/types';

const t = strings.chat;

/** Ancrage lisible d'un passage : page, ou section, ou timecode mm:ss. */
function anchorLabel(citation: CitationOut): string | null {
  if (citation.page != null) return t.pageAnchor(citation.page);
  if (citation.section_path.length > 0) return citation.section_path.join(' › ');
  if (citation.t0 != null) {
    return citation.t1 != null
      ? `${formatTimecode(citation.t0)} – ${formatTimecode(citation.t1)}`
      : formatTimecode(citation.t0);
  }
  return null;
}

interface SourceCardProps {
  citation: CitationOut;
  active: boolean;
  /** true une fois `citations_final` reçu : les non-citées s'atténuent. */
  finalized: boolean;
  onActivate: (rank: number) => void;
  onOpen: (citation: CitationOut) => void;
}

const SourceCard = forwardRef<HTMLDivElement, SourceCardProps>(function SourceCard(
  { citation, active, finalized, onActivate, onOpen },
  ref,
) {
  const anchor = anchorLabel(citation);
  const dimmed = finalized && !citation.was_cited;

  return (
    <div
      ref={ref}
      data-rank={citation.rank}
      onMouseEnter={() => onActivate(citation.rank)}
      className={cn(
        'rounded-md border bg-surface-1 p-3 transition-colors duration-150',
        active ? 'border-accent ring-1 ring-accent/40' : 'border-border',
        dimmed && 'opacity-55',
      )}
    >
      <div className="flex items-start gap-2.5">
        <span
          className={cn(
            'mt-0.5 inline-flex size-5 shrink-0 items-center justify-center rounded-sm text-xs font-semibold tabular-nums',
            active ? 'bg-accent text-on-accent' : 'bg-accent-soft text-accent',
          )}
        >
          {citation.rank}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <DocTypeIcon docType={citation.doc_type} size={12} />
            <p className="min-w-0 flex-1 truncate text-sm font-medium text-text-primary">
              {citation.document_title}
            </p>
          </div>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-text-muted">
            <span>{strings.docTypes[citation.doc_type]}</span>
            {anchor && (
              <>
                <span aria-hidden="true">·</span>
                <span>{anchor}</span>
              </>
            )}
          </p>
        </div>
      </div>

      <p className="mt-2 line-clamp-4 text-sm text-text-secondary">{citation.snippet}</p>

      <div className="mt-2 flex items-center justify-between gap-2">
        {dimmed ? (
          <span className="text-xs italic text-text-muted">{t.providedNotCited}</span>
        ) : (
          <span />
        )}
        {/* Ouvre la visionneuse ancrée au passage exact (US4, FR-011). */}
        <button
          type="button"
          onClick={() => onOpen(citation)}
          className="inline-flex items-center gap-1 text-xs text-accent hover:underline"
        >
          {t.openDocument}
          <ExternalLinkIcon size={12} />
        </button>
      </div>
    </div>
  );
});

interface SourcesPanelProps {
  open: boolean;
  citations: CitationOut[];
  activeRank: number | null;
  finalized: boolean;
  /** Réponse terminée sans aucune citation : empty state dédié. */
  noSourcesUsed: boolean;
  onActivate: (rank: number) => void;
  /** Ouvre la visionneuse ancrée sur le passage cité. */
  onOpen: (citation: CitationOut) => void;
  cardRef?: (rank: number, el: HTMLDivElement | null) => void;
}

export function SourcesPanel({
  open,
  citations,
  activeRank,
  finalized,
  noSourcesUsed,
  onActivate,
  onOpen,
  cardRef,
}: SourcesPanelProps) {
  if (!open) return null;

  const sorted = [...citations].sort((a, b) => a.rank - b.rank);

  return (
    <aside
      aria-label={t.sourcesLabel}
      className="flex w-80 shrink-0 flex-col border-l border-border bg-canvas"
    >
      <header className="flex h-14 shrink-0 items-center border-b border-border px-4">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-text-secondary">
          {t.sourcesLabel}
        </h2>
        {sorted.length > 0 && (
          <span className="ml-2 rounded-full bg-surface-2 px-2 py-0.5 text-xs text-text-muted tabular-nums">
            {sorted.length}
          </span>
        )}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {sorted.length === 0 ? (
          <p className="px-1 py-8 text-center text-sm text-text-muted">
            {noSourcesUsed ? t.noSourcesUsed : t.sourcesEmpty}
          </p>
        ) : (
          <div className="flex flex-col gap-2">
            {sorted.map((citation) => (
              <SourceCard
                key={citation.rank}
                ref={cardRef ? (el) => cardRef(citation.rank, el) : undefined}
                citation={citation}
                active={activeRank === citation.rank}
                finalized={finalized}
                onActivate={onActivate}
                onOpen={onOpen}
              />
            ))}
          </div>
        )}
      </div>
    </aside>
  );
}
