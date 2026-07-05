import { strings } from './strings';

/** Erreur API typée : code stable du contrat (R8) + message français prêt à afficher. */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
  }
}

/** Mappe un code d'erreur du contrat vers un message français propre. */
export function messageForCode(code: string, fallback?: string): string {
  return strings.errors[code] ?? fallback ?? strings.errors.unknown;
}

/** Message affichable pour une erreur quelconque (mutations, requêtes…). */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return strings.errors.unknown;
}
