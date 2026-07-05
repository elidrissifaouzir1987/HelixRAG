import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { setAccessToken } from './api';
import { streamChat } from './sse';
import type { ChatStreamHandlers } from './types';

/** Fabrique un corps de réponse SSE à partir de morceaux bruts (frontières arbitraires). */
function sseBody(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  let i = 0;
  return new ReadableStream<Uint8Array>({
    pull(controller) {
      if (i < chunks.length) {
        controller.enqueue(encoder.encode(chunks[i]));
        i += 1;
      } else {
        controller.close();
      }
    },
  });
}

function okResponse(chunks: string[]): Response {
  return new Response(sseBody(chunks), {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  });
}

describe('streamChat (client SSE)', () => {
  beforeEach(() => {
    setAccessToken('token-test');
  });
  afterEach(() => {
    vi.restoreAllMocks();
    setAccessToken(null);
  });

  it('parse et route chaque type d’événement, deltas accumulés à travers les frontières', async () => {
    // Les événements sont coupés à des endroits arbitraires (au milieu d'une trame).
    const raw =
      'event: message_start\ndata: {"message_id":"m1","model_id":"local"}\n\n' +
      'event: citations\ndata: {"passages":[]}\n\n' +
      'event: delta\ndata: {"text":"Bon"}\n\n' +
      'event: delta\ndata: {"text":"jour"}\n\n' +
      'event: citations_final\ndata: {"cited_ranks":[1]}\n\n' +
      'event: usage\ndata: {"input_tokens":10,"output_tokens":2,"cost_usd":0}\n\n' +
      'event: suggestions\ndata: {"items":["Suite ?"]}\n\n' +
      'event: done\ndata: {"message_id":"m1","state":"complete"}\n\n';
    // Découpage volontairement « méchant » pour tester le buffering.
    const chunks = [raw.slice(0, 30), raw.slice(30, 120), raw.slice(120)];

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(okResponse(chunks)),
    );

    const deltas: string[] = [];
    const events: string[] = [];
    const handlers: ChatStreamHandlers = {
      onMessageStart: () => events.push('start'),
      onCitations: () => events.push('citations'),
      onDelta: (d) => deltas.push(d.text),
      onCitationsFinal: () => events.push('final'),
      onUsage: () => events.push('usage'),
      onSuggestions: () => events.push('suggestions'),
      onDone: () => events.push('done'),
    };

    await streamChat('/conversations/c1/messages', { body: { content: 'x' }, ...handlers });

    expect(deltas.join('')).toBe('Bonjour');
    expect(events).toEqual([
      'start',
      'citations',
      'final',
      'usage',
      'suggestions',
      'done',
    ]);
  });

  it('route un événement error vers onError', async () => {
    const raw =
      'event: error\ndata: {"code":"provider_error","message":"panne"}\n\n';
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(okResponse([raw])));

    const onError = vi.fn();
    await streamChat('/conversations/c1/messages', { body: {}, onError });

    expect(onError).toHaveBeenCalledWith(
      expect.objectContaining({ code: 'provider_error', message: 'panne' }),
    );
  });

  it('sur 401 au démarrage, rafraîchit puis rejoue une fois', async () => {
    const raw = 'event: done\ndata: {"message_id":"m1","state":"complete"}\n\n';
    const fetchMock = vi
      .fn()
      // 1) POST initial → 401
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      // 2) POST /auth/refresh (déclenché par refreshSession) → session valide
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ access_token: 'new', user: {} }), { status: 200 }),
      )
      // 3) Rejeu du POST initial → flux OK
      .mockResolvedValueOnce(okResponse([raw]));
    vi.stubGlobal('fetch', fetchMock);

    const onDone = vi.fn();
    await streamChat('/conversations/c1/messages', { body: {}, onDone });

    expect(onDone).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('à l’abandon (AbortController), n’émet pas d’erreur', async () => {
    const controller = new AbortController();
    // fetch rejette avec AbortError quand le signal est abandonné.
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener('abort', () =>
              reject(new DOMException('aborted', 'AbortError')),
            );
          }),
      ),
    );

    const onError = vi.fn();
    const promise = streamChat('/conversations/c1/messages', {
      body: {},
      signal: controller.signal,
      onError,
    });
    controller.abort();
    await promise;

    expect(onError).not.toHaveBeenCalled();
  });
});
