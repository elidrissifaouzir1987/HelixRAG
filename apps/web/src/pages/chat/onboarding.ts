/**
 * Onboarding « corpus vide » (006-admin-packaging).
 *
 * Quand `GET /documents` renvoie `total: 0` ET que l'utilisateur n'a pas masqué le
 * parcours, le Chat affiche un onboarding 3 étapes à la place du WelcomeScreen. Le
 * choix « passer » est persistant via localStorage (clé `omniscia-onboarding-dismissed`),
 * jamais bloquant. Une fois masqué, le parcours ne réapparaît pas (dismiss définitif).
 */
export const ONBOARDING_DISMISSED_KEY = 'omniscia-onboarding-dismissed';

/** true si l'utilisateur a déjà masqué l'onboarding. */
export function isOnboardingDismissed(): boolean {
  try {
    return localStorage.getItem(ONBOARDING_DISMISSED_KEY) === '1';
  } catch {
    // Stockage indisponible : on montre l'onboarding (non bloquant).
    return false;
  }
}

/** Masque définitivement l'onboarding. */
export function dismissOnboarding(): void {
  try {
    localStorage.setItem(ONBOARDING_DISMISSED_KEY, '1');
  } catch {
    // Stockage indisponible : sans persistance, l'onboarding réapparaîtra — non bloquant.
  }
}
