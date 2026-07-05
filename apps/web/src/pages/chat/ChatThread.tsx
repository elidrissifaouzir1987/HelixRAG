import { useEffect, useRef } from 'react';
import { GlobeIcon, RefreshIcon } from '../../components/icons';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Spinner } from '../../components/ui/Spinner';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { MessageOut, ModelOut, QuotaExceeded, SsePlanStep, SseWebSearch } from '../../lib/types';
import type { DuelBranch } from './DuelColumns';
import { DuelColumns } from './DuelColumns';
import { MarkdownMessage } from './MarkdownMessage';
import { PlanSteps } from './PlanSteps';
import { QuotaMessage } from './QuotaMessage';
import { WebSearchIndicator } from './WebSearchIndicator';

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
  /** Branches d'un duel en cours (deux colonnes streamées) ; null hors duel. */
  duelBranches: DuelBranch[] | null;
  /** Étapes du plan d'une recherche approfondie en cours (vide hors mode deep). */
  planSteps: SsePlanStep[];
  /** État de la recherche web en cours (005-web-agentique) ; null si pas de bascule. */
  webSearch: SseWebSearch | null;
  /** Garde de quota (006) : 402 quota_exceeded du dernier envoi ; null sinon. */
  quotaError: QuotaExceeded | null;
  /**
   * « Étendre au web » disponible sous la dernière réponse : true si la conversation
   * a le web possible ET que la réponse n'a aucune source interne. null = masqué.
   */
  canExtendToWeb: boolean;
  activeRank: number | null;
  suggestions: string[];
  onOpenCitation: (rank: number) => void;
  onRegenerate: () => void;
  onExtendToWeb: () => void;
  onSuggestion: (text: string) => void;
  onChooseDuel: (messageId: string) => void;
}

/** Regroupe les messages assistants d'un même duel_group persisté (deux branches). */
function useDuelGroups(messages: MessageOut[]): Map<string, MessageOut[]> {
  const groups = new Map<string, MessageOut[]>();
  for (const message of messages) {
    if (message.role === 'assistant' && message.duel_group) {
      const list = groups.get(message.duel_group) ?? [];
      list.push(message);
      groups.set(message.duel_group, list);
    }
  }
  return groups;
}

export function ChatThread({
  messages,
  models,
  streaming,
  streamingContent,
  streamingActive,
  duelBranches,
  planSteps,
  webSearch,
  quotaError,
  canExtendToWeb,
  activeRank,
  suggestions,
  onOpenCitation,
  onRegenerate,
  onExtendToWeb,
  onSuggestion,
  onChooseDuel,
}: ChatThreadProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // Suivi du flux : on colle au bas à chaque mise à jour du contenu streamé.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' });
  }, [messages.length, streamingContent, duelBranches, planSteps, webSearch, quotaError]);

  const duelGroups = useDuelGroups(messages);
  const renderedGroups = new Set<string>();

  const lastMessage = messages[messages.length - 1];
  const lastIsAssistant = lastMessage?.role === 'assistant';
  const showRegenerate =
    lastIsAssistant &&
    !lastMessage.duel_group &&
    !streaming &&
    (lastMessage.state === 'interrupted' || lastMessage.state === 'error');

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6">
        {messages.map((message) => {
          if (message.role === 'user') {
            return (
              <div key={message.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-md rounded-tr-sm bg-accent-soft px-3.5 py-2.5 text-base text-text-primary">
                  <p className="whitespace-pre-wrap break-words">{message.content}</p>
                </div>
              </div>
            );
          }

          // Message assistant d'un duel persisté : rendu une seule fois pour le groupe,
          // les deux branches côte à côte, chacune « choisissable ».
          if (message.duel_group) {
            if (renderedGroups.has(message.duel_group)) return null;
            renderedGroups.add(message.duel_group);
            const group = duelGroups.get(message.duel_group) ?? [message];
            const branches: DuelBranch[] = group.map((m) => ({
              messageId: m.id,
              modelId: m.model_id ?? '',
              content: m.content,
              citations: m.citations,
              finalized: true,
            }));
            return (
              <div key={message.duel_group} className="flex flex-col gap-2">
                <span className="text-xs font-medium uppercase tracking-wide text-text-muted">
                  {t.assistantLabel}
                </span>
                <DuelColumns
                  branches={branches}
                  models={models}
                  streaming={streaming}
                  activeRank={activeRank}
                  onOpenCitation={onOpenCitation}
                  onChoose={onChooseDuel}
                />
              </div>
            );
          }

          return (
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
          );
        })}

        {/* Duel en cours : deux colonnes streamées côte à côte. */}
        {duelBranches && (
          <div className="flex flex-col gap-2" aria-live="polite">
            <span className="text-xs font-medium uppercase tracking-wide text-text-muted">
              {t.assistantLabel}
            </span>
            <DuelColumns
              branches={duelBranches}
              models={models}
              streaming={streaming}
              activeRank={activeRank}
              onOpenCitation={onOpenCitation}
              onChoose={onChooseDuel}
            />
          </div>
        )}

        {/* Plan d'une recherche approfondie en cours (étapes progressives). */}
        {planSteps.length > 0 && (
          <div aria-live="polite">
            <PlanSteps steps={planSteps} />
          </div>
        )}

        {/* Indicateur de recherche web (005-web-agentique, événement web_search). */}
        {webSearch && (
          <div aria-live="polite">
            <WebSearchIndicator state={webSearch} />
          </div>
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

        {/* Garde de quota (006) : message dédié après le dernier envoi bloqué (402). */}
        {quotaError && <QuotaMessage quota={quotaError} />}

        {(showRegenerate || (canExtendToWeb && !streaming)) && (
          <div className="flex flex-wrap items-center gap-2">
            {showRegenerate && (
              <Button variant="ghost" size="sm" onClick={onRegenerate}>
                <RefreshIcon size={14} />
                {t.regenerate}
              </Button>
            )}
            {/* « Étendre au web » : rejoue la question avec force_web (US1, FR-002). */}
            {canExtendToWeb && !streaming && (
              <Button
                variant="ghost"
                size="sm"
                onClick={onExtendToWeb}
                title={t.extendToWebHint}
                className="text-web hover:bg-web-soft"
              >
                <GlobeIcon size={14} />
                {t.extendToWeb}
              </Button>
            )}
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
