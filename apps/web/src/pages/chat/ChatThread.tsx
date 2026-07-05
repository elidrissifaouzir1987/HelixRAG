import { useEffect, useRef } from 'react';
import { RefreshIcon } from '../../components/icons';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Spinner } from '../../components/ui/Spinner';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { MessageOut, ModelOut } from '../../lib/types';
import { MarkdownMessage } from './MarkdownMessage';

const t = strings.chat;

function formatCost(usd: number): string {
  return usd < 0.01 ? '< 0,01 $' : `${usd.toFixed(2).replace('.', ',')} $`;
}

function modelLabel(modelId: string | null, models: ModelOut[]): string | null {
  if (!modelId) return null;
  return models.find((m) => m.id === modelId)?.label ?? modelId;
}

function MessageFooter({
  message,
  models,
}: {
  message: MessageOut;
  models: ModelOut[];
}) {
  const label = modelLabel(message.model_id, models);
  if (!label && !message.usage) return null;
  return (
    <p className="mt-2 flex flex-wrap items-center gap-x-2 text-xs text-text-muted">
      {label && <span>{t.modelOnMessage(label)}</span>}
      {label && message.usage && <span aria-hidden="true">·</span>}
      {message.usage && (
        <span>
          {t.usageOnMessage(
            message.usage.input_tokens + message.usage.output_tokens,
            formatCost(message.usage.cost_usd),
          )}
        </span>
      )}
    </p>
  );
}

interface ChatThreadProps {
  messages: MessageOut[];
  models: ModelOut[];
  streaming: boolean;
  /** Réponse assistant en cours (partiel) — affichée sous les messages persistés. */
  streamingContent: string | null;
  streamingActive: boolean;
  activeRank: number | null;
  suggestions: string[];
  onOpenCitation: (rank: number) => void;
  onRegenerate: () => void;
  onSuggestion: (text: string) => void;
}

export function ChatThread({
  messages,
  models,
  streaming,
  streamingContent,
  streamingActive,
  activeRank,
  suggestions,
  onOpenCitation,
  onRegenerate,
  onSuggestion,
}: ChatThreadProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // Suivi du flux : on colle au bas à chaque mise à jour du contenu streamé.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' });
  }, [messages.length, streamingContent]);

  const lastMessage = messages[messages.length - 1];
  const lastIsAssistant = lastMessage?.role === 'assistant';
  const showRegenerate =
    lastIsAssistant &&
    !streaming &&
    (lastMessage.state === 'interrupted' || lastMessage.state === 'error');

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6">
        {messages.map((message) =>
          message.role === 'user' ? (
            <div key={message.id} className="flex justify-end">
              <div className="max-w-[85%] rounded-md rounded-tr-sm bg-accent-soft px-3.5 py-2.5 text-base text-text-primary">
                <p className="whitespace-pre-wrap break-words">{message.content}</p>
              </div>
            </div>
          ) : (
            <div key={message.id} className="flex flex-col">
              <span className="mb-1 text-xs font-medium uppercase tracking-wide text-text-muted">
                {t.assistantLabel}
              </span>
              <MarkdownMessage
                content={message.content}
                citations={message.citations}
                activeRank={activeRank}
                onOpenCitation={onOpenCitation}
              />
              {(message.state === 'interrupted' || message.state === 'error') && (
                <Badge tone={message.state === 'error' ? 'danger' : 'warning'} className="mt-2 w-fit">
                  {message.state === 'error' ? t.errorBadge : t.interruptedBadge}
                </Badge>
              )}
              <MessageFooter message={message} models={models} />
            </div>
          ),
        )}

        {/* Message assistant en cours de streaming (avant persistance/refetch). */}
        {streamingActive && (
          <div className="flex flex-col" aria-live="polite" aria-atomic="false">
            <span className="mb-1 text-xs font-medium uppercase tracking-wide text-text-muted">
              {t.assistantLabel}
            </span>
            {streamingContent ? (
              <MarkdownMessage
                content={streamingContent}
                citations={[]}
                activeRank={activeRank}
                onOpenCitation={onOpenCitation}
              />
            ) : (
              <p className="flex items-center gap-2 text-base text-text-muted">
                <Spinner size="sm" />
                {t.thinking}
              </p>
            )}
          </div>
        )}

        {showRegenerate && (
          <div>
            <Button variant="ghost" size="sm" onClick={onRegenerate}>
              <RefreshIcon size={14} />
              {t.regenerate}
            </Button>
          </div>
        )}

        {/* Suggestions de suivi après la dernière réponse complète. */}
        {!streaming && suggestions.length > 0 && (
          <div className="flex flex-col gap-2">
            <p className="text-xs font-medium uppercase tracking-wide text-text-muted">
              {t.suggestionsLabel}
            </p>
            <div className="flex flex-wrap gap-2">
              {suggestions.map((suggestion, index) => (
                <button
                  key={index}
                  type="button"
                  onClick={() => onSuggestion(suggestion)}
                  className={cn(
                    'rounded-full border border-border bg-surface-1 px-3 py-1.5 text-left text-sm text-text-secondary',
                    'transition-colors duration-150 hover:border-accent hover:text-accent',
                  )}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>
    </div>
  );
}
