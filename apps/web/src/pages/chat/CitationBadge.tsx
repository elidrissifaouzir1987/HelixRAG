import { GlobeIcon } from '../../components/icons';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import { isWebCitation } from '../../lib/types';
import type { CitationOut } from '../../lib/types';

/**
 * Badge de citation `[n]` inline : focusable (a11y), survol = extrait en infobulle,
 * clic = ouvre le panneau sources et met la citation en évidence.
 *
 * 005-web-agentique : une citation web (`origin === 'web'`) est visuellement distincte
 * (teinte sarcelle + icône globe) d'une citation corpus (accent iris) — jamais confondues.
 */
export function CitationBadge({
  citation,
  active,
  onOpen,
}: {
  citation: CitationOut;
  active: boolean;
  onOpen: () => void;
}) {
  const web = isWebCitation(citation);
  return (
    <button
      type="button"
      onClick={onOpen}
      title={web && citation.site ? `${citation.site} — ${citation.snippet}` : citation.snippet}
      aria-label={
        web
          ? strings.chat.webCitationBadgeLabel(citation.rank)
          : strings.chat.citationBadgeLabel(citation.rank)
      }
      data-rank={citation.rank}
      data-origin={web ? 'web' : 'internal'}
      className={cn(
        'mx-0.5 inline-flex min-w-5 items-center justify-center gap-0.5 rounded-sm px-1 align-baseline text-xs font-medium tabular-nums',
        'transition-colors duration-150',
        web
          ? active
            ? 'bg-web text-on-web'
            : 'bg-web-soft text-web hover:bg-web hover:text-on-web'
          : active
            ? 'bg-accent text-on-accent'
            : 'bg-accent-soft text-accent hover:bg-accent hover:text-on-accent',
      )}
    >
      {web && <GlobeIcon size={10} className="shrink-0" />}
      {citation.rank}
    </button>
  );
}
