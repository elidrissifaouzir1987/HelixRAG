import { strings } from '../../lib/strings';
import type { GraphColorMode } from './graphStyle';
import { ENTITY_KINDS, GRAPH_RELATIONS, resolveGraphPalette } from './graphTheme';

const t = strings.graph;

/**
 * Légende discrète du graphe : une pastille par type d'entité + la forme document,
 * et la liste des relations d'arête. Rendue en overlay dans un coin du canvas.
 * En couleur « Communautés », la liste des types laisse place à une phrase
 * (les couleurs sont calculées, pas de correspondance fixe à légender).
 */
export function GraphLegend({ colorMode = 'kind' }: { colorMode?: GraphColorMode }) {
  const palette = resolveGraphPalette();

  return (
    <div className="pointer-events-none flex max-w-[14rem] flex-col gap-2 rounded-md border border-border bg-surface-1/90 p-3 text-xs shadow-sm backdrop-blur">
      <p className="font-semibold text-text-primary">{t.legendTitle}</p>

      {colorMode === 'community' ? (
        <p className="text-text-secondary">{t.legendCommunities}</p>
      ) : (
        <div className="flex flex-col gap-1">
          <p className="font-medium uppercase tracking-wide text-text-muted">{t.legendEntities}</p>
          <ul className="flex flex-wrap gap-x-3 gap-y-1">
            {ENTITY_KINDS.map((kind) => (
              <li key={kind} className="flex items-center gap-1.5 text-text-secondary">
                <span
                  aria-hidden="true"
                  className="size-2.5 rounded-full"
                  style={{ backgroundColor: palette.entity[kind] }}
                />
                {t.entityKinds[kind]}
              </li>
            ))}
            <li className="flex items-center gap-1.5 text-text-secondary">
              <span
                aria-hidden="true"
                className="size-2.5 rounded-[2px]"
                style={{ backgroundColor: palette.document }}
              />
              {t.legendDocument}
            </li>
          </ul>
        </div>
      )}

      <div className="flex flex-col gap-1">
        <p className="font-medium uppercase tracking-wide text-text-muted">{t.legendRelations}</p>
        <p className="text-text-secondary">
          {GRAPH_RELATIONS.map((relation) => t.relations[relation]).join(' · ')}
        </p>
      </div>
    </div>
  );
}
