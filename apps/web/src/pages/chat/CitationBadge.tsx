import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { CitationOut } from '../../lib/types';

/**
 * Badge de citation `[n]` inline : focusable (a11y), survol = extrait en infobulle,
 * clic = ouvre le panneau sources et met la citation en évidence.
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
  return (
    <button
      type="button"
      onClick={onOpen}
      title={citation.snippet}
      aria-label={strings.chat.citationBadgeLabel(citation.rank)}
      data-rank={citation.rank}
      className={cn(
        'mx-0.5 inline-flex min-w-5 items-center justify-center rounded-sm px-1 align-baseline text-xs font-medium tabular-nums',
        'transition-colors duration-150',
        active
          ? 'bg-accent text-on-accent'
          : 'bg-accent-soft text-accent hover:bg-accent hover:text-on-accent',
      )}
    >
      {citation.rank}
    </button>
  );
}
