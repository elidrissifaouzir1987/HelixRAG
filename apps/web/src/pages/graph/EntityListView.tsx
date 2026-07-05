import { DocTypeIcon } from '../../components/DocTypeIcon';
import { Badge } from '../../components/ui/Badge';
import { strings } from '../../lib/strings';
import type { GraphNode } from '../../lib/types';
import { nodeColor, resolveGraphPalette } from './graphTheme';

const t = strings.graph;

/**
 * Alternative accessible au canvas (a11y) : les nœuds triés par degré décroissant,
 * chacun cliquable → ouvre le même panneau que dans le graphe. C'est aussi le repli
 * utilisé par les tests (jsdom n'a pas de canvas exploitable).
 */
export function EntityListView({
  nodes,
  onNodeClick,
  selectedNodeId,
}: {
  nodes: GraphNode[];
  onNodeClick: (node: GraphNode) => void;
  selectedNodeId?: string | null;
}) {
  const palette = resolveGraphPalette();
  const sorted = [...nodes].sort((a, b) => b.degree - a.degree);

  return (
    <ul
      aria-label={t.viewList}
      className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1"
    >
      {sorted.map((node) => (
        <li key={node.id}>
          <button
            type="button"
            onClick={() => onNodeClick(node)}
            aria-current={selectedNodeId === node.id || undefined}
            className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-surface-2 aria-[current]:bg-accent-soft"
          >
            {node.kind === 'entity' ? (
              <span
                aria-hidden="true"
                className="size-3 shrink-0 rounded-full"
                style={{ backgroundColor: nodeColor(node, palette) }}
              />
            ) : (
              node.doc_type && <DocTypeIcon docType={node.doc_type} />
            )}
            <span className="min-w-0 flex-1 truncate text-sm font-medium text-text-primary">
              {node.label}
            </span>
            {node.kind === 'entity' && node.entity_kind && (
              <Badge tone="neutral">{t.entityKinds[node.entity_kind] ?? node.entity_kind}</Badge>
            )}
            <span className="shrink-0 text-xs text-text-muted">
              {t.entityDegreeValue(node.degree)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
