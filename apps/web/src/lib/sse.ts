import { getAccessToken, refreshSession } from './api';
import { strings } from './strings';
import type { ChatStreamHandlers, QuotaExceeded } from './types';

/**
 * Client SSE du flux de réponse chat (contracts/sse.md).
 *
 * - POST + ReadableStream : le contrat exige un corps de requête, donc EventSource
 *   (GET only) ne convient pas. On lit le flux `text/event-stream` à la main.
 * - Auth Bearer comme le client REST. Le refresh silencieux NE s'applique PAS en cours
 *   de flux ; si le POST initial renvoie 401, on rafraîchit puis on rejoue UNE fois.
 * - `AbortController` (paramètre `signal`) pour le bouton stop : à l'abandon, le serveur
 *   finalise le message en `interrupted` avec le partiel (pas d'erreur remontée).
 * - Chaque événement (`event:` + `data:`) est routé vers le callback typé correspondant ;
 *   un `error` déclenche `onError` (toast + état message côté appelant).
 */

const BASE_URL = '/api/v1';

interface StreamOptions extends ChatStreamHandlers {
  body?: unknown;
  signal?: AbortSignal;
}

interface SseFrame {
  event: string;
  data: string;
}

/** Découpe un buffer texte en trames SSE complètes (séparées par une ligne vide). */
function drainFrames(buffer: string): { frames: SseFrame[]; rest: string } {
  const frames: SseFrame[] = [];
  // Les blocs d'événement sont séparés par \n\n (tolère \r\n).
  const normalized = buffer.replace(/\r\n/g, '\n');
  const parts = normalized.split('\n\n');
  const rest = parts.pop() ?? '';
  for (const part of parts) {
    let event = 'message';
    const dataLines: string[] = [];
    for (const line of part.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim();
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''));
    }
    if (dataLines.length > 0) frames.push({ event, data: dataLines.join('\n') });
  }
  return { frames, rest };
}

function dispatch(frame: SseFrame, handlers: ChatStreamHandlers): void {
  let data: unknown;
  try {
    data = JSON.parse(frame.data);
  } catch {
    return; // trame malformée : on l'ignore silencieusement
  }
  switch (frame.event) {
    case 'message_start':
      handlers.onMessageStart?.(data as never);
      break;
    case 'citations':
      handlers.onCitations?.(data as never);
      break;
    case 'delta':
      handlers.onDelta?.(data as never);
      break;
    case 'citations_final':
      handlers.onCitationsFinal?.(data as never);
      break;
    case 'usage':
      handlers.onUsage?.(data as never);
      break;
    case 'suggestions':
      handlers.onSuggestions?.(data as never);
      break;
    case 'plan_step':
      handlers.onPlanStep?.(data as never);
      break;
    case 'web_search':
      handlers.onWebSearch?.(data as never);
      break;
    case 'done':
      handlers.onDone?.(data as never);
      break;
    case 'error':
      handlers.onError?.(data as never);
      break;
    default:
      break;
  }
}

async function openStream(path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
  const token = getAccessToken();
  return fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    credentials: 'include',
    signal,
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body ?? {}),
  });
}

/**
 * Ouvre un flux SSE et route chaque événement vers son callback. Résout à la fin du flux
 * (ou à l'abandon) ; ne rejette pas sur `error` applicatif (routé vers `onError`).
 */
export async function streamChat(path: string, options: StreamOptions): Promise<void> {
  const { body, signal, ...handlers } = options;

  let response: Response;
  try {
    response = await openStream(path, body, signal);
    // 401 au démarrage uniquement : refresh puis un seul rejeu (jamais en cours de flux).
    if (response.status === 401) {
      const session = await refreshSession();
      if (session) {
        response = await openStream(path, body, signal);
      }
    }
  } catch {
    if (signal?.aborted) return;
    handlers.onError?.({ code: 'network', message: strings.errors.network });
    return;
  }

  if (!response.ok || !response.body) {
    // Erreur de démarrage : on tente d'extraire le code du contrat d'erreur JSON.
    let code = 'provider_error';
    let message = strings.chat.errors.provider_error;
    // 006 : la garde de quota renvoie 402 quota_exceeded {limit_usd, spent_usd, resets_at}
    // AVANT tout flux ; on remonte ces champs pour un message dédié dans le fil.
    let quota: QuotaExceeded | undefined;
    try {
      const payload = (await response.json()) as {
        error?: {
          code?: string;
          message?: string;
          limit_usd?: number;
          spent_usd?: number;
          resets_at?: string;
        };
      };
      if (payload.error?.code) code = payload.error.code;
      message = strings.chat.errors[code] ?? strings.errors[code] ?? message;
      const e = payload.error;
      if (
        code === 'quota_exceeded' &&
        e &&
        typeof e.limit_usd === 'number' &&
        typeof e.spent_usd === 'number' &&
        typeof e.resets_at === 'string'
      ) {
        quota = { limit_usd: e.limit_usd, spent_usd: e.spent_usd, resets_at: e.resets_at };
      }
    } catch {
      /* corps non JSON : message générique */
    }
    handlers.onError?.({ code, message, quota });
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const { frames, rest } = drainFrames(buffer);
      buffer = rest;
      for (const frame of frames) dispatch(frame, handlers);
    }
    // Trame résiduelle éventuelle sans double saut de ligne final.
    const tail = drainFrames(buffer + '\n\n');
    for (const frame of tail.frames) dispatch(frame, handlers);
  } catch (error) {
    // Abandon volontaire (stop) : le serveur finalise en `interrupted`, pas d'erreur UI.
    if (signal?.aborted || (error instanceof DOMException && error.name === 'AbortError')) return;
    handlers.onError?.({ code: 'network', message: strings.errors.network });
  } finally {
    reader.releaseLock();
  }
}
