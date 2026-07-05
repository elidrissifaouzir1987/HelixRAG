import { GlobeIcon } from '../../components/icons';
import { Spinner } from '../../components/ui/Spinner';
import { strings } from '../../lib/strings';
import type { SseWebSearch } from '../../lib/types';

const t = strings.chat;

/**
 * Indicateur de recherche web dans le fil (005-web-agentique, événement `web_search`).
 *
 * - `searching` : « Recherche web en cours… » + les requêtes émises (spinner).
 * - `done` : « N résultats web » (globe).
 * - `unavailable` : note discrète « recherche web indisponible, réponse corpus seul ».
 */
export function WebSearchIndicator({ state }: { state: SseWebSearch }) {
  if (state.status === 'unavailable') {
    return (
      <p className="flex items-center gap-2 text-sm text-text-muted">
        <GlobeIcon size={14} className="shrink-0 opacity-70" />
        {t.webSearchUnavailable}
      </p>
    );
  }

  const searching = state.status === 'searching';

  return (
    <div className="flex flex-col gap-1.5 rounded-md border border-web/30 bg-web-soft px-3.5 py-3">
      <p className="flex items-center gap-2 text-sm font-medium text-web">
        {searching ? <Spinner size="sm" /> : <GlobeIcon size={14} className="shrink-0" />}
        {searching ? t.webSearching : t.webSearchDone(state.results ?? 0)}
      </p>
      {state.queries.length > 0 && (
        <p className="flex flex-wrap items-center gap-1.5 text-xs text-text-secondary">
          <span className="text-text-muted">{t.webSearchQueries} :</span>
          {state.queries.map((query, index) => (
            <span
              key={index}
              className="rounded-sm bg-surface-1 px-1.5 py-0.5 text-text-primary"
            >
              {query}
            </span>
          ))}
        </p>
      )}
    </div>
  );
}
