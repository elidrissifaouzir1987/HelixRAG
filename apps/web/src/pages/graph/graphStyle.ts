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
