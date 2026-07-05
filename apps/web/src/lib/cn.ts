/** Concatène des classes conditionnelles (mini clsx maison, zéro dépendance). */
export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ');
}
