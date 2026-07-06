import { useQuery } from '@tanstack/react-query';
import { Suspense, lazy, useEffect, useMemo, useState } from 'react';
import { SearchIcon } from '../components/icons';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { Input } from '../components/ui/Input';
import { Select } from '../components/ui/Select';
import { Spinner } from '../components/ui/Spinner';
import { api } from '../lib/api';
import { cn } from '../lib/cn';
import { strings } from '../lib/strings';
import type { EntityKind, GraphNode } from '../lib/types';
import { useAuthStore } from '../stores/auth';
import { EntityListView } from './graph/EntityListView';
import { ExtractDialog } from './graph/ExtractDialog';
import { GraphLegend } from './graph/GraphLegend';
import {
  loadGraphColors,
  loadGraphStyle,
  saveGraphColors,
  saveGraphStyle,
  type GraphColorMode,
  type GraphStyleMode,
} from './graph/graphStyle';
import { ENTITY_KINDS } from './graph/graphTheme';
import { NodePanel } from './graph/NodePanel';

const t = strings.graph;

// Canvas force-graph chargé à la demande : d3-force + le moteur de rendu partent
// dans un chunk séparé, hors du bundle initial (cf. réponse de tâche).
const GraphCanvas = lazy(() => import('./graph/GraphCanvas'));

type GraphView = 'graph' | 'list';

function CanvasFallback() {
  return (
    <div className="flex h-full items-center justify-center gap-2 text-sm text-text-muted">
      <Spinner size="sm" />
      {t.loading}
    </div>
  );
}

export function GraphPage() {
  const isAdmin = useAuthStore((state) => state.user?.role === 'admin');

  // Filtres
  const [entityKind, setEntityKind] = useState('');
  const [collectionId, setCollectionId] = useState('');
  const [search, setSearch] = useState('');
  const [q, setQ] = useState('');

  // Affichage + sélection
  const [view, setView] = useState<GraphView>('graph');
  const [styleMode, setStyleMode] = useState<GraphStyleMode>(() => loadGraphStyle());
  const [colorMode, setColorMode] = useState<GraphColorMode>(() => loadGraphColors());
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [focusNodeId, setFocusNodeId] = useState<string | null>(null);
  const [extractOpen, setExtractOpen] = useState(false);

  // Recherche par nom avec debounce 300 ms (comme la Bibliothèque).
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(search.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [search]);

  const collectionsQuery = useQuery({
    queryKey: ['collections'],
    queryFn: () => api.listCollections(),
  });

  const graphQuery = useQuery({
    queryKey: ['graph', { entityKind, collectionId, q }],
    queryFn: () =>
      api.getGraph({
        entity_kind: (entityKind || undefined) as EntityKind | undefined,
        collection_id: collectionId || undefined,
        q: q || undefined,
      }),
  });

  const graph = graphQuery.data;
  const nodes = useMemo(() => graph?.nodes ?? [], [graph]);

  // Le nœud sélectionné doit rester cohérent avec le jeu de nœuds courant.
  useEffect(() => {
    if (selectedNode && !nodes.some((node) => node.id === selectedNode.id)) {
      setSelectedNode(null);
    }
  }, [nodes, selectedNode]);

  const handleFocusNode = (nodeId: string) => {
    setView('graph');
    setFocusNodeId(nodeId);
  };

  const handleStyleMode = (mode: GraphStyleMode) => {
    setStyleMode(mode);
    saveGraphStyle(mode);
  };

  const handleColorMode = (mode: GraphColorMode) => {
    setColorMode(mode);
    saveGraphColors(mode);
  };

  const isEmpty = graph !== undefined && graph.total_nodes === 0 && !q && !entityKind && !collectionId;

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      {/* Barre de filtres */}
      <div className="flex flex-wrap items-center gap-2 border-b border-border px-6 py-3">
        <h1 className="mr-2 text-lg font-semibold text-text-primary">{t.title}</h1>

        <div className="relative">
          <SearchIcon
            size={14}
            className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-text-muted"
          />
          <Input
            type="search"
            aria-label={t.searchLabel}
            placeholder={t.searchPlaceholder}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="w-52 flex-none pl-8"
          />
        </div>

        <Select
          aria-label={t.filterKind}
          value={entityKind}
          onChange={(event) => setEntityKind(event.target.value)}
          className="w-44 flex-none"
        >
          <option value="">{strings.library.allTypes}</option>
          {ENTITY_KINDS.map((kind) => (
            <option key={kind} value={kind}>
              {t.entityKinds[kind]}
            </option>
          ))}
        </Select>

        <Select
          aria-label={t.filterCollection}
          value={collectionId}
          onChange={(event) => setCollectionId(event.target.value)}
          className="w-52 flex-none"
        >
          <option value="">{t.allCollections}</option>
          {(collectionsQuery.data ?? []).map((collection) => (
            <option key={collection.id} value={collection.id}>
              {collection.name}
            </option>
          ))}
        </Select>

        {/* Réglages de rendu (style + couleur) — pertinents en vue graphe */}
        {view === 'graph' && (
          <>
            <div
              role="group"
              aria-label={t.styleToggleLabel}
              className="ml-auto flex items-center gap-0.5 rounded-sm border border-border p-0.5"
            >
              {(['constellation', 'obsidian'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => handleStyleMode(mode)}
                  aria-pressed={styleMode === mode}
                  className={cn(
                    'rounded-[4px] px-3 py-1 text-sm font-medium transition-colors',
                    styleMode === mode
                      ? 'bg-accent-soft text-accent'
                      : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                  )}
                >
                  {mode === 'constellation' ? t.styleConstellation : t.styleObsidian}
                </button>
              ))}
            </div>
            <div
              role="group"
              aria-label={t.colorToggleLabel}
              className="flex items-center gap-0.5 rounded-sm border border-border p-0.5"
            >
              {(['kind', 'community'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => handleColorMode(mode)}
                  aria-pressed={colorMode === mode}
                  className={cn(
                    'rounded-[4px] px-3 py-1 text-sm font-medium transition-colors',
                    colorMode === mode
                      ? 'bg-accent-soft text-accent'
                      : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                  )}
                >
                  {mode === 'kind' ? t.colorByKind : t.colorByCommunity}
                </button>
              ))}
            </div>
          </>
        )}

        {/* Bascule graphe / liste (a11y) */}
        <div
          role="group"
          aria-label={t.viewToggleLabel}
          className={cn(
            'flex items-center gap-0.5 rounded-sm border border-border p-0.5',
            view !== 'graph' && 'ml-auto',
          )}
        >
          {(['graph', 'list'] as const).map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setView(value)}
              aria-pressed={view === value}
              className={cn(
                'rounded-[4px] px-3 py-1 text-sm font-medium transition-colors',
                view === value
                  ? 'bg-accent-soft text-accent'
                  : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
              )}
            >
              {value === 'graph' ? t.viewGraph : t.viewList}
            </button>
          ))}
        </div>
      </div>

      {/* Bandeau de troncature */}
      {graph?.truncated && (
        <div className="border-b border-border bg-warning-soft px-6 py-2">
          <p className="text-sm text-warning">{t.truncatedBanner(nodes.length)}</p>
        </div>
      )}

      {/* Corps : graphe/liste + panneau latéral */}
      <div className="flex min-h-0 flex-1">
        <div className="relative min-w-0 flex-1">
          {graphQuery.isPending ? (
            <CanvasFallback />
          ) : graphQuery.isError ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
              <p className="text-base text-danger">{t.loadError}</p>
              <Button variant="ghost" size="sm" onClick={() => void graphQuery.refetch()}>
                {strings.common.retry}
              </Button>
            </div>
          ) : isEmpty ? (
            <div className="flex h-full items-center justify-center p-6">
              <EmptyState
                title={t.emptyTitle}
                description={isAdmin ? t.emptyDescription : t.emptyDescriptionMember}
                action={
                  isAdmin ? (
                    <Button onClick={() => setExtractOpen(true)}>{t.extractCta}</Button>
                  ) : undefined
                }
              />
            </div>
          ) : view === 'list' ? (
            <div className="h-full overflow-y-auto p-6">
              <EntityListView
                nodes={nodes}
                onNodeClick={setSelectedNode}
                selectedNodeId={selectedNode?.id}
              />
            </div>
          ) : (
            graph && (
              <>
                <Suspense fallback={<CanvasFallback />}>
                  <GraphCanvas
                    data={graph}
                    onNodeClick={setSelectedNode}
                    focusNodeId={focusNodeId}
                    selectedNodeId={selectedNode?.id}
                    styleMode={styleMode}
                    colorMode={colorMode}
                  />
                </Suspense>
                <div className="absolute bottom-4 left-4">
                  <GraphLegend colorMode={colorMode} />
                </div>
              </>
            )
          )}
        </div>

        {selectedNode && (
          <NodePanel
            node={selectedNode}
            onClose={() => setSelectedNode(null)}
            onFocusNode={handleFocusNode}
          />
        )}
      </div>

      {extractOpen && (
        <ExtractDialog open onOpenChange={(open) => !open && setExtractOpen(false)} />
      )}
    </div>
  );
}
