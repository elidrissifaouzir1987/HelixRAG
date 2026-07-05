import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ForceGraphMethods, NodeObject } from 'react-force-graph-2d';
import ForceGraph2D from 'react-force-graph-2d';
import type { GraphEdge, GraphNode, GraphOut } from '../../lib/types';
import {
  edgeColor,
  nodeColor,
  nodeRadius,
  resolveGraphPalette,
  type GraphPalette,
} from './graphTheme';

/**
 * Rendu canvas du graphe — direction « constellation vivante » :
 *
 * - le layout se pose, puis chaque nœud DÉRIVE doucement autour de sa position
 *   (force sinusoïdale perpétuelle, coupée si prefers-reduced-motion) ;
 * - chaque nœud porte un halo de sa propre couleur (profondeur sans coût) ;
 * - survol = « spotlight » : le nœud et ses voisins restent allumés, le reste
 *   s'estompe — la structure se lit d'un geste ;
 * - étiquettes : sélection toujours, hubs au zoom moyen, tout au zoom fort.
 *
 * Chargé en React.lazy (chunk séparé) ; budget 60 fps à ~350 nœuds tenu en
 * évitant shadowBlur de masse (halo = second disque translucide, pas d'ombre).
 */

type ForceNode = NodeObject<GraphNode>;

interface GraphCanvasProps {
  data: GraphOut;
  onNodeClick: (node: GraphNode) => void;
  /** Nœud à recentrer (action « Carte ») ; le graphe s'y déplace en douceur. */
  focusNodeId?: string | null;
  selectedNodeId?: string | null;
}

/** Phase stable par nœud (dérive désynchronisée, déterministe par id). */
function phaseOf(id: string): number {
  let h = 0;
  for (let i = 0; i < id.length; i += 1) h = (h * 31 + id.charCodeAt(i)) | 0;
  return (h % 628) / 100; // [0 ; 2π[
}

/** Ajoute un canal alpha à une couleur oklch()/rgb() de token. */
function withAlpha(color: string, alpha: number): string {
  if (color.endsWith(')') && !color.includes('/')) {
    return `${color.slice(0, -1)} / ${alpha})`;
  }
  return color;
}

export default function GraphCanvas({
  data,
  onNodeClick,
  focusNodeId,
  selectedNodeId,
}: GraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<ForceGraphMethods<GraphNode, GraphEdge> | undefined>(undefined);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [palette, setPalette] = useState<GraphPalette>(() => resolveGraphPalette());
  const hoverRef = useRef<string | null>(null);
  const hasZoomedRef = useRef(false);

  const reducedMotion = useMemo(
    () =>
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    [],
  );

  // Palette resynchronisée à chaque bascule de thème (data-theme sur <html>).
  useEffect(() => {
    const observer = new MutationObserver(() => setPalette(resolveGraphPalette()));
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme'],
    });
    return () => observer.disconnect();
  }, []);

  // Taille suivie du conteneur (le canvas a besoin de dimensions explicites).
  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const update = () =>
      setSize({ width: element.clientWidth, height: element.clientHeight });
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // force-graph mute l'objet graphData (positions x/y) : copie stable.
  const graphData = useMemo(
    () => ({
      nodes: data.nodes.map((node) => ({ ...node })),
      links: data.edges.map((edge) => ({ ...edge })),
    }),
    [data],
  );

  // Un refiltrage remplace les nœuds : un hover latché sur un id disparu
  // estomperait tout le nouveau graphe jusqu'au prochain mouvement de souris.
  useEffect(() => {
    hoverRef.current = null;
  }, [data]);

  // Adjacence pour le spotlight de survol (nœud → voisins directs).
  const neighbors = useMemo(() => {
    const map = new Map<string, Set<string>>();
    for (const edge of data.edges) {
      if (!map.has(edge.src)) map.set(edge.src, new Set());
      if (!map.has(edge.dst)) map.set(edge.dst, new Set());
      map.get(edge.src)!.add(edge.dst);
      map.get(edge.dst)!.add(edge.src);
    }
    return map;
  }, [data.edges]);

  const inSpotlight = useCallback(
    (id: string): boolean => {
      const hover = hoverRef.current;
      if (!hover) return true; // pas de survol : tout le monde est allumé
      return id === hover || (neighbors.get(hover)?.has(id) ?? false);
    },
    [neighbors],
  );

  // Recentrage « Carte » : déplacement + léger zoom sur le nœud demandé.
  useEffect(() => {
    if (!focusNodeId) return;
    const graph = graphRef.current;
    if (!graph) return;
    const target = graphData.nodes.find((node) => node.id === focusNodeId) as
      | ForceNode
      | undefined;
    if (target && typeof target.x === 'number' && typeof target.y === 'number') {
      graph.centerAt(target.x, target.y, 600);
      graph.zoom(2.4, 600);
    }
  }, [focusNodeId, graphData]);

  // Forces : écartement (anti-hairball) + DÉRIVE perpétuelle (constellation).
  useEffect(() => {
    const fg = graphRef.current;
    if (!fg) return;
    fg.d3Force('charge')?.strength(-120);
    fg.d3Force('link')?.distance(50);

    if (!reducedMotion) {
      // Force sinusoïdale minuscule, indépendante d'alpha : une fois le layout
      // posé (les autres forces s'éteignent avec alpha), elle seule subsiste et
      // fait « flotter » les nœuds autour de leur position d'équilibre.
      let t = 0;
      const float = () => {
        t += 0.016;
        for (const node of graphData.nodes as ForceNode[]) {
          const phase = phaseOf(node.id);
          node.vx = (node.vx ?? 0) + Math.sin(t * 0.9 + phase) * 0.012;
          node.vy = (node.vy ?? 0) + Math.cos(t * 0.7 + phase * 1.3) * 0.012;
        }
      };
      float.initialize = () => undefined;
      fg.d3Force('float', float as never);
    }

    hasZoomedRef.current = false;
    fg.d3ReheatSimulation?.();
  }, [graphData, reducedMotion]);

  const labelDegreeThreshold = useMemo(() => {
    const degrees = graphData.nodes.map((n) => n.degree).sort((a, b) => b - a);
    if (degrees.length === 0) return Infinity;
    return degrees[Math.min(Math.floor(degrees.length * 0.1), degrees.length - 1)] || Infinity;
  }, [graphData.nodes]);

  return (
    <div ref={containerRef} className="relative h-full w-full">
      {/* Vignette d'ambiance : légère lueur accent au centre, s'efface aux bords. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(ellipse 70% 60% at 50% 42%, color-mix(in oklab, var(--accent) 5%, transparent), transparent 70%)',
        }}
      />
      {size.width > 0 && (
        <ForceGraph2D<GraphNode, GraphEdge>
          ref={graphRef}
          graphData={graphData}
          onEngineStop={() => {
            if (!hasZoomedRef.current) {
              hasZoomedRef.current = true;
              graphRef.current?.zoomToFit(400, 40);
            }
          }}
          // alphaMin=0 : la simulation ne s'arrête jamais — les forces de layout
          // s'éteignent d'elles-mêmes (alpha→0) et seule la dérive subsiste.
          d3AlphaMin={reducedMotion ? 0.001 : 0}
          d3VelocityDecay={0.35}
          width={size.width}
          height={size.height}
          backgroundColor="transparent"
          nodeRelSize={1}
          nodeVal={(node) => {
            const r = nodeRadius(node.degree);
            return r * r;
          }}
          nodeLabel={(node) => node.label}
          onNodeClick={(node) => onNodeClick(node as GraphNode)}
          onNodeHover={(node) => {
            hoverRef.current = node ? String(node.id) : null;
            const el = containerRef.current;
            if (el) el.style.cursor = node ? 'pointer' : '';
          }}
          nodeCanvasObject={(node, ctx, globalScale) => {
            const n = node as ForceNode;
            const radius = nodeRadius(n.degree);
            const color = nodeColor(n, palette);
            const isSelected = selectedNodeId === n.id;
            const lit = inSpotlight(n.id) || isSelected;
            const x = n.x ?? 0;
            const y = n.y ?? 0;

            ctx.save();
            // Spotlight : hors du voisinage survolé, tout s'estompe.
            ctx.globalAlpha = lit ? 1 : 0.1;

            // Halo : second disque translucide de la couleur du nœud — la
            // profondeur « lumineuse » sans le coût de shadowBlur en masse.
            if (lit) {
              ctx.fillStyle = withAlpha(color, isSelected ? 0.4 : 0.22);
              ctx.beginPath();
              ctx.arc(x, y, radius * 1.9, 0, 2 * Math.PI);
              ctx.fill();
            }

            ctx.fillStyle = color;
            if (n.kind === 'document') {
              // Documents : carré arrondi (forme distincte des entités rondes).
              const s = radius * 1.6;
              ctx.beginPath();
              if (typeof ctx.roundRect === 'function') {
                ctx.roundRect(x - s / 2, y - s / 2, s, s, s * 0.3);
              } else {
                ctx.rect(x - s / 2, y - s / 2, s, s);
              }
              ctx.fill();
            } else {
              ctx.beginPath();
              ctx.arc(x, y, radius, 0, 2 * Math.PI);
              ctx.fill();
              // Cœur éclairci : petite brillance qui donne du volume au disque.
              ctx.fillStyle = 'rgba(255, 255, 255, 0.28)';
              ctx.beginPath();
              ctx.arc(x - radius * 0.28, y - radius * 0.3, radius * 0.42, 0, 2 * Math.PI);
              ctx.fill();
            }

            if (isSelected) {
              ctx.strokeStyle = palette.label;
              ctx.lineWidth = 1.6 / globalScale;
              ctx.beginPath();
              ctx.arc(x, y, radius + 2.5 / globalScale, 0, 2 * Math.PI);
              ctx.stroke();
            }

            // Étiquettes : sélection/survol toujours, hubs au zoom moyen,
            // tout au zoom fort — jamais sur un nœud estompé.
            const isHovered = hoverRef.current === n.id;
            const isHub = n.degree >= labelDegreeThreshold;
            const showLabel =
              lit &&
              (isSelected ||
                isHovered ||
                globalScale >= 3 ||
                (isHub && globalScale >= 1.1) ||
                (hoverRef.current !== null && globalScale >= 1.4));
            if (showLabel) {
              const fontSize = Math.max(2.5, 11 / globalScale);
              const text = n.label.length > 34 ? `${n.label.slice(0, 33)}…` : n.label;
              ctx.font = `${isSelected || isHovered ? '600 ' : ''}${fontSize}px Inter, sans-serif`;
              const width = ctx.measureText(text).width;
              ctx.fillStyle = palette.labelHalo;
              ctx.fillRect(x - width / 2 - 1.5, y + radius + 1, width + 3, fontSize + 2);
              ctx.fillStyle = palette.label;
              ctx.textAlign = 'center';
              ctx.textBaseline = 'top';
              ctx.fillText(text, x, y + radius + 2);
            }
            ctx.restore();
          }}
          nodePointerAreaPaint={(node, paintColor, ctx) => {
            const n = node as ForceNode;
            const radius = nodeRadius(n.degree);
            ctx.fillStyle = paintColor;
            ctx.beginPath();
            ctx.arc(n.x ?? 0, n.y ?? 0, radius + 3, 0, 2 * Math.PI);
            ctx.fill();
          }}
          linkColor={(link) => {
            const edge = link as GraphEdge & { source?: unknown; target?: unknown };
            const base = edgeColor(edge.relation, palette);
            const hover = hoverRef.current;
            if (!hover) return withAlpha(base, 0.5);
            const srcId =
              typeof edge.source === 'object' && edge.source
                ? String((edge.source as ForceNode).id)
                : String(edge.src);
            const dstId =
              typeof edge.target === 'object' && edge.target
                ? String((edge.target as ForceNode).id)
                : String(edge.dst);
            const litEdge = srcId === hover || dstId === hover;
            return withAlpha(base, litEdge ? 0.9 : 0.05);
          }}
          linkWidth={(link) => {
            const edge = link as GraphEdge;
            if (edge.relation === 'contredit') return 1.6;
            return hoverRef.current ? 1.1 : 0.5;
          }}
          linkLineDash={(link) =>
            (link as GraphEdge).relation === 'contredit' ? [3, 2] : null}
          linkLabel={(link) => (link as GraphEdge).relation}
          minZoom={0.2}
          maxZoom={8}
        />
      )}
    </div>
  );
}
