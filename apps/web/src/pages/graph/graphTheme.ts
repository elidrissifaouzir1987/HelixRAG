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
// Les valeurs de kind viennent de l'API (anglais) ; les tokens gardent leurs noms FR.
const entityVar: Record<EntityKind, string> = {
  person: '--graph-personne',
  org: '--graph-organisation',
  project: '--graph-projet',
  tech: '--graph-technologie',
  event: '--graph-evenement',
  other: '--graph-autre',
};

/** Ordre stable des types (légende, filtres). */
export const ENTITY_KINDS: EntityKind[] = [
  'person',
  'org',
  'project',
  'tech',
  'event',
  'other',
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
  /** Cartouche translucide derrière les étiquettes (lisibilité sur les arêtes). */
  labelHalo: string;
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
    person: '#d9744f',
    org: '#5a7fd0',
    project: '#6a58c9',
    tech: '#3fae9c',
    event: '#c79a3f',
    other: '#8a8a96',
  };
  for (const kind of ENTITY_KINDS) {
    entity[kind] = cssVar(styles, entityVar[kind], entityFallback[kind]);
  }

  return {
    entity,
    document: cssVar(styles, '--graph-document', '#6a6a76'),
    edge: cssVar(styles, '--graph-edge', '#cccccc'),
    labelHalo: cssVar(styles, '--graph-label-halo', 'rgba(127,127,127,0.06)'),
    edgeContradiction: cssVar(styles, '--graph-edge-contredit', '#d0503a'),
    label: cssVar(styles, '--text-primary', '#222222'),
  };
}

/** Couleur d'un nœud selon son type (entité) ou sa nature (document). */
export function nodeColor(node: GraphNode, palette: GraphPalette): string {
  if (node.kind === 'document') return palette.document;
  return palette.entity[node.entity_kind ?? 'other'] ?? palette.entity.other;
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

/** Rayon en style Obsidian : points plus petits et plus resserrés (vault-like). */
export function nodeRadiusObsidian(degree: number): number {
  return Math.max(2, Math.min(9, 2 + Math.sqrt(Math.max(0, degree)) * 1.25));
}

/**
 * Couleur d'une communauté Louvain : teintes espacées par l'angle d'or (137,5°)
 * — des couleurs bien distinctes quel que soit le nombre de communautés, en
 * OKLCH (luminance/chroma constants, lisibles sur les deux thèmes).
 */
export function communityColor(index: number): string {
  const hue = Math.round((index * 137.5) % 360);
  return `oklch(0.66 0.15 ${hue})`;
}
