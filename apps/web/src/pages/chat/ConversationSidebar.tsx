import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { DotsIcon, PencilIcon, PlusIcon, TrashIcon } from '../../components/icons';
import { Button } from '../../components/ui/Button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from '../../components/ui/Dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '../../components/ui/DropdownMenu';
import { Skeleton } from '../../components/ui/Skeleton';
import { cn } from '../../lib/cn';
import { relativeDate } from '../../lib/format';
import { strings } from '../../lib/strings';
import type { ConversationOut } from '../../lib/types';

const t = strings.chat;

/** Champ de renommage inline : Entrée valide, Échap annule, blur valide. */
function RenameField({
  initial,
  onCommit,
  onCancel,
}: {
  initial: string;
  onCommit: (title: string) => void;
  onCancel: () => void;
}) {
  const [value, setValue] = useState(initial);
  const ref = useRef<HTMLInputElement>(null);

  useEffect(() => {
    ref.current?.focus();
    ref.current?.select();
  }, []);

  const commit = () => {
    const trimmed = value.trim();
    if (trimmed && trimmed !== initial) onCommit(trimmed);
    else onCancel();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      commit();
    } else if (event.key === 'Escape') {
      event.preventDefault();
      onCancel();
    }
  };

  return (
    <input
      ref={ref}
      value={value}
      aria-label={t.renameLabel}
      onChange={(event) => setValue(event.target.value)}
      onKeyDown={handleKeyDown}
      onBlur={commit}
      className={cn(
        'w-full rounded-sm border border-accent bg-surface-1 px-2.5 py-2 text-sm font-medium text-text-primary',
        'focus:outline-none focus:ring-2 focus:ring-ring/25',
      )}
    />
  );
}

interface ConversationRowProps {
  conversation: ConversationOut;
  active: boolean;
  editing: boolean;
  onSelect: (id: string) => void;
  onStartRename: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onCancelRename: () => void;
  onRequestDelete: (conversation: ConversationOut) => void;
}

function ConversationRow({
  conversation,
  active,
  editing,
  onSelect,
  onStartRename,
  onRename,
  onCancelRename,
  onRequestDelete,
}: ConversationRowProps) {
  const title = conversation.title?.trim() || t.untitled;

  if (editing) {
    return (
      <li>
        <RenameField
          initial={conversation.title?.trim() || ''}
          onCommit={(next) => onRename(conversation.id, next)}
          onCancel={onCancelRename}
        />
      </li>
    );
  }

  return (
    <li className="group/row relative">
      <button
        type="button"
        aria-current={active ? 'true' : undefined}
        aria-label={t.selectConversation(title)}
        onClick={() => onSelect(conversation.id)}
        onDoubleClick={() => onStartRename(conversation.id)}
        className={cn(
          'flex w-full flex-col items-start gap-0.5 rounded-sm py-2 pl-2.5 pr-9 text-left',
          'transition-colors duration-150',
          active
            ? 'bg-accent-soft text-accent'
            : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
        )}
      >
        <span className="w-full truncate text-sm font-medium">{title}</span>
        <span className={cn('text-xs', active ? 'text-accent/80' : 'text-text-muted')}>
          {relativeDate(conversation.updated_at)}
        </span>
      </button>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            aria-label={t.conversationMenu(title)}
            className={cn(
              'absolute right-1.5 top-1.5 inline-flex size-7 items-center justify-center rounded-sm text-text-muted',
              'opacity-0 transition-opacity duration-150 focus-visible:opacity-100 group-hover/row:opacity-100',
              'hover:bg-surface-2 hover:text-text-primary data-[state=open]:opacity-100',
            )}
          >
            <DotsIcon size={14} />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          <DropdownMenuItem onSelect={() => onStartRename(conversation.id)}>
            <PencilIcon size={14} />
            {t.rename}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem danger onSelect={() => onRequestDelete(conversation)}>
            <TrashIcon size={14} />
            {t.deleteConversation}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </li>
  );
}

export function ConversationSidebar({
  conversations,
  activeId,
  loading,
  error,
  creating,
  onSelect,
  onNew,
  onRetry,
  onRename,
  onDelete,
}: {
  conversations: ConversationOut[];
  activeId: string | null;
  loading: boolean;
  error: boolean;
  creating: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onRetry: () => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
}) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<ConversationOut | null>(null);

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
            {conversations.map((conversation) => (
              <ConversationRow
                key={conversation.id}
                conversation={conversation}
                active={conversation.id === activeId}
                editing={editingId === conversation.id}
                onSelect={onSelect}
                onStartRename={setEditingId}
                onRename={(id, title) => {
                  setEditingId(null);
                  onRename(id, title);
                }}
                onCancelRename={() => setEditingId(null)}
                onRequestDelete={setPendingDelete}
              />
            ))}
          </ul>
        )}
      </nav>

      {pendingDelete && (
        <Dialog open onOpenChange={(open) => !open && setPendingDelete(null)}>
          <DialogContent>
            <DialogTitle>{t.deleteConversationTitle}</DialogTitle>
            <DialogDescription>
              {t.deleteConversationConfirm(pendingDelete.title?.trim() || t.untitled)}
            </DialogDescription>
            <DialogFooter>
              <Button variant="ghost" onClick={() => setPendingDelete(null)}>
                {strings.common.cancel}
              </Button>
              <Button
                variant="danger"
                onClick={() => {
                  onDelete(pendingDelete.id);
                  setPendingDelete(null);
                }}
              >
                {strings.common.delete}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}
