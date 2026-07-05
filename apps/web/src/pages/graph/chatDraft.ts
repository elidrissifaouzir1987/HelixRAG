/**
 * Brouillon de question transféré du Graphe vers le Chat (US1 / FR-003).
 *
 * Le Graphe ne peut pas éditer ChatPage (travaillé en parallèle). Il dépose donc
 * un brouillon dans sessionStorage sous la clé `omniscia-draft` puis navigue vers
 * `/chat`. ChatPage lira cette clé au montage de son composer et l'effacera
 * (câblage ultérieur documenté dans la réponse de tâche).
 *
 * Convention : valeur = texte brut à pré-remplir dans la zone de saisie. La clé est
 * consommée puis retirée par le lecteur pour éviter de re-pré-remplir au retour.
 */
export const CHAT_DRAFT_KEY = 'omniscia-draft';

/** Dépose un brouillon de question à pré-remplir dans le Chat. */
export function setChatDraft(text: string): void {
  try {
    sessionStorage.setItem(CHAT_DRAFT_KEY, text);
  } catch {
    // stockage indisponible : le brouillon est simplement perdu, non bloquant.
  }
}

/** Lit et consomme (retire) le brouillon en attente. À appeler côté Chat. */
export function consumeChatDraft(): string | null {
  try {
    const value = sessionStorage.getItem(CHAT_DRAFT_KEY);
    if (value !== null) sessionStorage.removeItem(CHAT_DRAFT_KEY);
    return value;
  } catch {
    return null;
  }
}
