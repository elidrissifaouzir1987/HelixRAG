import { useEffect, useMemo, useRef, useState } from 'react';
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
 * Rendu canvas du graphe (react-force-graph-2d). Isolé dans son propre module :
 * la page le charge en import dynamique (React.lazy) pour que d3-force + le moteur
 * de rendu ne pèsent pas sur le bundle initial (chunk séparé ~140 kB gzip).
 *
 * - Nœuds entités : disques colorés par type, taille ∝ degré.
 * - Nœuds documents : carrés (forme distincte), teinte sobre.
 * - Arêtes typées : « contredit » en rouge, le reste discret.
 * - Zoom/déplacement natifs du composant ; recentrage exposé via `focusNodeId`.
 */

type ForceNode = NodeObject<GraphNode>;

interface GraphCanvasProps {
  data: GraphOut;
  onNodeClick: (node: GraphNode) => void;
  /** Nœud à recentrer (action « Carte ») ; le graphe s'y déplace en douceur. */
  focusNodeId?: string | null;
  selectedNodeId?: string | null;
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

  // Recalcule la palette à chaque bascule de thème : le thème est piloté par
  // l'attribut data-theme sur <html> (pas de store réactif), on l'observe donc
  // pour resynchroniser les couleurs canvas avec les variables CSS calculées.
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

  // force-graph mute l'objet graphData (positions x/y) : on lui passe une copie
  // stable dérivée des données, ré-instanciée seulement quand les données changent.
  const graphData = useMemo(
    () => ({
      nodes: data.nodes.map((node) => ({ ...node })),
      links: data.edges.map((edge) => ({ ...edge })),
    }),
    [data],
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

  // Seuil « hub » : ~10 % des nœuds les plus connectés portent leur étiquette
  // dès le zoom moyen (les autres au zoom fort ou à la sélection).
  const hasZoomedRef = useRef(false);

  // Écartement : répulsion plus forte et liens plus longs que les défauts —
  // indispensable à 300+ nœuds pour sortir du « hairball ».
  useEffect(() => {
    const fg = graphRef.current;
    if (!fg) return;
    fg.d3Force('charge')?.strength(-120);
    fg.d3Force('link')?.distance(50);
    hasZoomedRef.current = false;
    fg.d3ReheatSimulation?.();
  }, [graphData]);

  const labelDegreeThreshold = useMemo(() => {
    const degrees = graphData.nodes.map((n) => n.degree).sort((a, b) => b - a);
    if (degrees.length === 0) return Infinity;
    return degrees[Math.min(Math.floor(degrees.length * 0.1), degrees.length - 1)] || Infinity;
  }, [graphData.nodes]);

  return (
    <div ref={containerRef} className="relative h-full w-full">
      {size.width > 0 && (
        <ForceGraph2D<GraphNode, GraphEdge>
          ref={graphRef}
          graphData={graphData}
          onEngineStop={() => hasZoomedRef.current || (hasZoomedRef.current = true, graphRef.current?.zoomToFit(400, 40))}
          d3VelocityDecay={0.3}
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
          nodeCanvasObject={(node, ctx, globalScale) => {
            const n = node as ForceNode;
            const radius = nodeRadius(n.degree);
            const color = nodeColor(n, palette);
            const isSelected = selectedNodeId === n.id;
            const x = n.x ?? 0;
            const y = n.y ?? 0;

            ctx.save();
            ctx.fillStyle = color;
            ctx.strokeStyle = palette.label;
            ctx.lineWidth = isSelected ? 2 / globalScale : 0;

            if (n.kind === 'document') {
              // Documents : carré (forme distincte des entités rondes).
              const s = radius * 1.7;
              ctx.beginPath();
              ctx.rect(x - s / 2, y - s / 2, s, s);
              ctx.fill();
              if (isSelected) ctx.stroke();
            } else {
              ctx.beginPath();
              ctx.arc(x, y, radius, 0, 2 * Math.PI);
              ctx.fill();
              if (isSelected) ctx.stroke();
            }

            // Étiquettes : le hairball vient de « tout étiqueter » — on n'affiche
            // que la sélection, les hubs (au zoom moyen) puis tout au zoom fort.
            const isHub = n.degree >= labelDegreeThreshold;
            const showLabel =
              isSelected || globalScale >= 3 || (isHub && globalScale >= 1.1);
            if (showLabel) {
              const fontSize = Math.max(2.5, 11 / globalScale);
              const text = n.label.length > 34 ? `${n.label.slice(0, 33)}…` : n.label;
              ctx.font = `${isSelected ? '600 ' : ''}${fontSize}px Inter, sans-serif`;
              const width = ctx.measureText(text).width;
              // Cartouche translucide : le texte reste lisible sur les arêtes.
              ctx.fillStyle = palette.labelHalo;
              ctx.fillRect(
                x - width / 2 - 1.5, y + radius + 1, width + 3, fontSize + 2,
              );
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
            ctx.arc(n.x ?? 0, n.y ?? 0, radius + 2, 0, 2 * Math.PI);
            ctx.fill();
          }}
          linkColor={(link) => edgeColor((link as GraphEdge).relation, palette)}
          linkWidth={(link) =>
            (link as GraphEdge).relation === 'contredit' ? 1.6 : 0.6}
          linkLineDash={(link) =>
            (link as GraphEdge).relation === 'contredit' ? [3, 2] : null}
          linkLabel={(link) => (link as GraphEdge).relation}
          cooldownTicks={100}
          minZoom={0.2}
          maxZoom={8}
        />
      )}
    </div>
  );
}
