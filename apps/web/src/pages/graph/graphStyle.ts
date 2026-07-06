/**
 * Style de rendu du canvas du graphe — préférence persistée (006 post-livraison).
 *
 * - `constellation` : la direction d'origine — dérive flottante, halos colorés,
 *   documents en carrés arrondis.
 * - `obsidian` : lecture calme façon vault Obsidian — petits disques pleins,
 *   liens hairline, étiquettes sous les nœuds révélées au zoom, layout posé.
 */

export type GraphStyleMode = 'constellation' | 'obsidian';

export const GRAPH_STYLE_KEY = 'omniscia-graph-style';

export function loadGraphStyle(): GraphStyleMode {
  try {
    const value = window.localStorage.getItem(GRAPH_STYLE_KEY);
    return value === 'obsidian' ? 'obsidian' : 'constellation';
  } catch {
    return 'constellation';
  }
}

export function saveGraphStyle(mode: GraphStyleMode): void {
  try {
    window.localStorage.setItem(GRAPH_STYLE_KEY, mode);
  } catch {
    // stockage indisponible (navigation privée stricte) : préférence de session.
  }
}

/**
 * Couleur des nœuds : par type d'entité (défaut, légende fixe) ou par
 * communauté Louvain calculée côté serveur (inspiré de Graphify) — les
 * groupes thématiques du corpus se lisent d'un coup d'œil.
 */
export type GraphColorMode = 'kind' | 'community';

export const GRAPH_COLORS_KEY = 'omniscia-graph-colors';

export function loadGraphColors(): GraphColorMode {
  try {
    const value = window.localStorage.getItem(GRAPH_COLORS_KEY);
    return value === 'community' ? 'community' : 'kind';
  } catch {
    return 'kind';
  }
}

export function saveGraphColors(mode: GraphColorMode): void {
  try {
    window.localStorage.setItem(GRAPH_COLORS_KEY, mode);
  } catch {
    // stockage indisponible : préférence de session.
  }
}
