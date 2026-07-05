import { forwardRef } from 'react';
import { DocTypeIcon } from '../../components/DocTypeIcon';
import { ExternalLinkIcon, GlobeIcon } from '../../components/icons';
import { cn } from '../../lib/cn';
import { formatTimecode } from '../../lib/format';
import { strings } from '../../lib/strings';
import { isWebCitation } from '../../lib/types';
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

/** Domaine lisible d'une citation web (site fourni, ou host de l'URL en repli). */
function webSite(citation: CitationOut): string {
  if (citation.site) return citation.site;
  if (citation.url) {
    try {
      return new URL(citation.url).hostname.replace(/^www\./, '');
    } catch {
      /* URL malformée : repli sur le titre */
    }
  }
  return citation.web_title ?? citation.document_title;
}

/** Pastille « favicon-lettre » : première lettre du domaine, teinte web. */
function SiteAvatar({ site }: { site: string }) {
  const letter = site.replace(/^[^a-z0-9]*/i, '').charAt(0).toUpperCase() || '?';
  return (
    <span
      aria-hidden="true"
      className="inline-flex size-5 shrink-0 items-center justify-center rounded-sm bg-web-soft text-xs font-semibold text-web"
    >
      {letter}
    </span>
  );
}

interface CardCommonProps {
  citation: CitationOut;
  active: boolean;
  finalized: boolean;
  onActivate: (rank: number) => void;
}

/** Carte d'une citation web : favicon-lettre, titre de page, domaine, lien externe (pas de viewer). */
const WebSourceCard = forwardRef<HTMLDivElement, CardCommonProps>(function WebSourceCard(
  { citation, active, finalized, onActivate },
  ref,
) {
  const dimmed = finalized && !citation.was_cited;
  const site = webSite(citation);
  const title = citation.web_title ?? citation.document_title ?? site;

  return (
    <div
      ref={ref}
      data-rank={citation.rank}
      data-origin="web"
      onMouseEnter={() => onActivate(citation.rank)}
      className={cn(
        'rounded-md border bg-surface-1 p-3 transition-colors duration-150',
        active ? 'border-web ring-1 ring-web/40' : 'border-border',
        dimmed && 'opacity-55',
      )}
    >
      <div className="flex items-start gap-2.5">
        <span
          className={cn(
            'mt-0.5 inline-flex size-5 shrink-0 items-center justify-center rounded-sm text-xs font-semibold tabular-nums',
            active ? 'bg-web text-on-web' : 'bg-web-soft text-web',
          )}
        >
          {citation.rank}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <SiteAvatar site={site} />
            <p className="min-w-0 flex-1 truncate text-sm font-medium text-text-primary">
              {title}
            </p>
          </div>
          <p className="mt-0.5 truncate text-xs text-web">{site}</p>
        </div>
      </div>

      <p className="mt-2 line-clamp-4 text-sm text-text-secondary">{citation.snippet}</p>

      <div className="mt-2 flex items-center justify-between gap-2">
        {dimmed ? (
          <span className="text-xs italic text-text-muted">{t.providedNotCited}</span>
        ) : (
          <span />
        )}
        {citation.url && (
          <a
            href={citation.url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={t.openWebPageLabel(title)}
            className="inline-flex items-center gap-1 text-xs text-web hover:underline"
          >
            {t.openWebPage}
            <ExternalLinkIcon size={12} />
            <span className="sr-only">{t.newTab}</span>
          </a>
        )}
      </div>
    </div>
  );
});

interface CorpusCardProps extends CardCommonProps {
  onOpen: (citation: CitationOut) => void;
}

/** Carte d'une citation corpus : type, ancrage, extrait, ouverture de la visionneuse. */
const SourceCard = forwardRef<HTMLDivElement, CorpusCardProps>(function SourceCard(
  { citation, active, finalized, onActivate, onOpen },
  ref,
) {
  const anchor = anchorLabel(citation);
  const dimmed = finalized && !citation.was_cited;

  return (
    <div
      ref={ref}
      data-rank={citation.rank}
      data-origin="internal"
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

/** En-tête d'une section (Corpus / Web) avec compteur. */
function SectionHeader({
  label,
  count,
  web,
}: {
  label: string;
  count: number;
  web?: boolean;
}) {
  return (
    <div className="flex items-center gap-2">
      {web && <GlobeIcon size={12} className="text-web" />}
      <h3
        className={cn(
          'text-xs font-semibold uppercase tracking-wide',
          web ? 'text-web' : 'text-text-secondary',
        )}
      >
        {label}
      </h3>
      <span className="rounded-full bg-surface-2 px-1.5 py-0.5 text-xs text-text-muted tabular-nums">
        {count}
      </span>
    </div>
  );
}

interface SourcesPanelProps {
  open: boolean;
  citations: CitationOut[];
  activeRank: number | null;
  finalized: boolean;
  /** Réponse terminée sans aucune citation : empty state dédié. */
  noSourcesUsed: boolean;
  onActivate: (rank: number) => void;
  /** Ouvre la visionneuse ancrée sur le passage cité (corpus uniquement). */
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
  // Scission par origine (005-web-agentique) : deux sections « Corpus » et « Web ».
  const corpus = sorted.filter((c) => !isWebCitation(c));
  const web = sorted.filter((c) => isWebCitation(c));
  const total = sorted.length;

  return (
    <aside
      aria-label={t.sourcesLabel}
      className="flex w-80 shrink-0 flex-col border-l border-border bg-canvas"
    >
      <header className="flex h-14 shrink-0 items-center border-b border-border px-4">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-text-secondary">
          {t.sourcesLabel}
        </h2>
        {total > 0 && (
          <span className="ml-2 rounded-full bg-surface-2 px-2 py-0.5 text-xs text-text-muted tabular-nums">
            {total}
          </span>
        )}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {total === 0 ? (
          <p className="px-1 py-8 text-center text-sm text-text-muted">
            {noSourcesUsed ? t.noSourcesUsed : t.sourcesEmpty}
          </p>
        ) : (
          <div className="flex flex-col gap-4">
            {corpus.length > 0 && (
              <section aria-label={t.sourcesSectionCorpus} className="flex flex-col gap-2">
                {/* En-tête de section seulement si les deux origines coexistent. */}
                {web.length > 0 && (
                  <SectionHeader label={t.sourcesSectionCorpus} count={corpus.length} />
                )}
                {corpus.map((citation) => (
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
              </section>
            )}

            {web.length > 0 && (
              <section aria-label={t.sourcesSectionWeb} className="flex flex-col gap-2">
                <SectionHeader label={t.sourcesSectionWeb} count={web.length} web />
                {web.map((citation) => (
                  <WebSourceCard
                    key={citation.rank}
                    ref={cardRef ? (el) => cardRef(citation.rank, el) : undefined}
                    citation={citation}
                    active={activeRank === citation.rank}
                    finalized={finalized}
                    onActivate={onActivate}
                  />
                ))}
              </section>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
