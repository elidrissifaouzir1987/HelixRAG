import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { CheckIcon } from '../../components/icons';
import { Spinner } from '../../components/ui/Spinner';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { CitationOut, ModelOut } from '../../lib/types';
import { MarkdownMessage } from './MarkdownMessage';

const t = strings.chat;

/** État d'une des deux branches d'un duel (piloté par message_id côté ChatPage). */
export interface DuelBranch {
  messageId: string | null;
  modelId: string;
  content: string;
  citations: CitationOut[];
  finalized: boolean;
}

function modelLabel(modelId: string, models: ModelOut[]): string {
  return models.find((m) => m.id === modelId)?.label ?? modelId;
}

function DuelColumn({
  branch,
  models,
  streaming,
  activeRank,
  onOpenCitation,
  onChoose,
}: {
  branch: DuelBranch;
  models: ModelOut[];
  streaming: boolean;
  activeRank: number | null;
  onOpenCitation: (rank: number) => void;
  onChoose: (() => void) | null;
}) {
  const label = modelLabel(branch.modelId, models);
  return (
    <section
      aria-label={t.duelColumnLabel(label)}
      className="flex min-w-0 flex-1 flex-col rounded-md border border-border bg-surface-1"
    >
      <header className="flex shrink-0 items-center gap-2 border-b border-border px-3 py-2">
        <Badge tone="accent">{label}</Badge>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {branch.content ? (
          <MarkdownMessage
            content={branch.content}
            citations={branch.citations}
            activeRank={activeRank}
            onOpenCitation={onOpenCitation}
          />
        ) : (
          <p className="flex items-center gap-2 text-sm text-text-muted">
            <Spinner size="sm" />
            {t.thinking}
          </p>
        )}
      </div>
      {/* « Continuer avec celle-ci » : disponible dès que le flux est terminé. */}
      {onChoose && !streaming && branch.finalized && (
        <div className="shrink-0 border-t border-border p-2">
          <Button
            variant="ghost"
            size="sm"
            className="w-full justify-center"
            onClick={onChoose}
          >
            <CheckIcon size={14} />
            {t.duelContinue}
          </Button>
        </div>
      )}
    </section>
  );
}

/** Deux réponses de modèles côte à côte (US4, FR-010). */
export function DuelColumns({
  branches,
  models,
  streaming,
  activeRank,
  onOpenCitation,
  onChoose,
}: {
  branches: DuelBranch[];
  models: ModelOut[];
  streaming: boolean;
  activeRank: number | null;
  onOpenCitation: (rank: number) => void;
  onChoose: (messageId: string) => void;
}) {
  return (
    <div className={cn('grid gap-3', 'grid-cols-1 md:grid-cols-2')}>
      {branches.map((branch, index) => (
        <DuelColumn
          key={branch.messageId ?? branch.modelId ?? index}
          branch={branch}
          models={models}
          streaming={streaming}
          activeRank={activeRank}
          onOpenCitation={onOpenCitation}
          onChoose={branch.messageId ? () => onChoose(branch.messageId as string) : null}
        />
      ))}
    </div>
  );
}
