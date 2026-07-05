import type { EntityKind, GraphNode, GraphRelation } from '../../lib/types';

/**
 * Ponts entre le design system et le canvas force-graph.
 *
 * Le canvas peint sur un `<canvas>` (hors DOM stylé), il ne peut donc pas hériter
 * des classes Tailwind : on lit les variables CSS calculées sur `document.documentElement`
 * au runtime pour rester synchrone avec le thème actif (clair/sombre). Les couleurs
 * viennent toutes de tokens.css (--graph-*).
 */

/** Variable CSS de la teinte d'un type d'entité. */
const entityVar: Record<EntityKind, string> = {
  personne: '--graph-personne',
  organisation: '--graph-organisation',
  projet: '--graph-projet',
  technologie: '--graph-technologie',
  evenement: '--graph-evenement',
  autre: '--graph-autre',
};

/** Ordre stable des types (légende, filtres). */
export const ENTITY_KINDS: EntityKind[] = [
  'personne',
  'organisation',
  'projet',
  'technologie',
  'evenement',
  'autre',
];

/** Relations mises en avant dans la légende. */
export const GRAPH_RELATIONS: GraphRelation[] = [
  'mentionne',
  'co_occurre',
  'ecrit_par',
  'versionne',
  'contredit',
];

/** Couleurs résolues d'une palette de graphe (une par type + document + arêtes). */
export interface GraphPalette {
  entity: Record<EntityKind, string>;
  document: string;
  edge: string;
  edgeContradiction: string;
  label: string;
}

/** Lit une variable CSS calculée, avec repli si l'environnement (jsdom) ne la fournit pas. */
function cssVar(styles: CSSStyleDeclaration, name: string, fallback: string): string {
  const value = styles.getPropertyValue(name).trim();
  return value || fallback;
}

/**
 * Résout la palette depuis les variables CSS calculées du thème courant.
 * Appelée à la volée (montage + changement de thème) car `getComputedStyle`
 * renvoie la valeur effective du thème actif.
 */
export function resolveGraphPalette(): GraphPalette {
  // jsdom : getComputedStyle ne résout pas les var() de feuilles importées → replis sobres.
  const styles =
    typeof window !== 'undefined'
      ? window.getComputedStyle(document.documentElement)
      : ({ getPropertyValue: () => '' } as unknown as CSSStyleDeclaration);

  const entity = {} as Record<EntityKind, string>;
  const entityFallback: Record<EntityKind, string> = {
    personne: '#d9744f',
    organisation: '#5a7fd0',
    projet: '#6a58c9',
    technologie: '#3fae9c',
    evenement: '#c79a3f',
    autre: '#8a8a96',
  };
  for (const kind of ENTITY_KINDS) {
    entity[kind] = cssVar(styles, entityVar[kind], entityFallback[kind]);
  }

  return {
    entity,
    document: cssVar(styles, '--graph-document', '#6a6a76'),
    edge: cssVar(styles, '--graph-edge', '#cccccc'),
    edgeContradiction: cssVar(styles, '--graph-edge-contredit', '#d0503a'),
    label: cssVar(styles, '--text-primary', '#222222'),
  };
}

/** Couleur d'un nœud selon son type (entité) ou sa nature (document). */
export function nodeColor(node: GraphNode, palette: GraphPalette): string {
  if (node.kind === 'document') return palette.document;
  return palette.entity[node.entity_kind ?? 'autre'] ?? palette.entity.autre;
}

/** Couleur d'une arête : rouge pour « contredit », discrète sinon. */
export function edgeColor(relation: GraphRelation, palette: GraphPalette): string {
  return relation === 'contredit' ? palette.edgeContradiction : palette.edge;
}

/**
 * Rayon d'un nœud ∝ degré (racine carrée pour éviter que les hubs écrasent tout).
 * Borné pour rester lisible même sur un graphe dense.
 */
export function nodeRadius(degree: number): number {
  return Math.max(3, Math.min(14, 3 + Math.sqrt(Math.max(0, degree)) * 1.8));
}
