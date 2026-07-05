import { PlusIcon } from '../../components/icons';
import { Button } from '../../components/ui/Button';
import { Skeleton } from '../../components/ui/Skeleton';
import { cn } from '../../lib/cn';
import { relativeDate } from '../../lib/format';
import { strings } from '../../lib/strings';
import type { ConversationOut } from '../../lib/types';

const t = strings.chat;

export function ConversationSidebar({
  conversations,
  activeId,
  loading,
  error,
  creating,
  onSelect,
  onNew,
  onRetry,
}: {
  conversations: ConversationOut[];
  activeId: string | null;
  loading: boolean;
  error: boolean;
  creating: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onRetry: () => void;
}) {
  return (
    <div
      aria-label={t.conversationsLabel}
      className="flex w-64 shrink-0 flex-col border-r border-border bg-canvas"
    >
      <div className="p-3">
        <Button className="w-full" loading={creating} onClick={onNew}>
          <PlusIcon size={14} />
          {t.newConversation}
        </Button>
      </div>

      <nav aria-label={t.conversationsLabel} className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {loading ? (
          <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-1.5 p-1">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-11 w-full rounded-sm" />
            ))}
          </div>
        ) : error ? (
          <div className="flex flex-col items-start gap-2 px-2 py-4">
            <p className="text-sm text-danger">{t.conversationsLoadError}</p>
            <Button variant="ghost" size="sm" onClick={onRetry}>
              {strings.common.retry}
            </Button>
          </div>
        ) : conversations.length === 0 ? (
          <p className="px-2 py-6 text-center text-sm text-text-muted">{t.noConversations}</p>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {conversations.map((conversation) => {
              const title = conversation.title?.trim() || t.untitled;
              const active = conversation.id === activeId;
              return (
                <li key={conversation.id}>
                  <button
                    type="button"
                    aria-current={active ? 'true' : undefined}
                    aria-label={t.selectConversation(title)}
                    onClick={() => onSelect(conversation.id)}
                    className={cn(
                      'flex w-full flex-col items-start gap-0.5 rounded-sm px-2.5 py-2 text-left',
                      'transition-colors duration-150',
                      active
                        ? 'bg-accent-soft text-accent'
                        : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                    )}
                  >
                    <span className="w-full truncate text-sm font-medium">{title}</span>
                    <span
                      className={cn(
                        'text-xs',
                        active ? 'text-accent/80' : 'text-text-muted',
                      )}
                    >
                      {relativeDate(conversation.updated_at)}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </nav>
    </div>
  );
}
