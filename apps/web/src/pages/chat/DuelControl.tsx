import { useMemo, useState } from 'react';
import { SwordsIcon, XIcon } from '../../components/icons';
import { Badge } from '../../components/ui/Badge';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from '../../components/ui/Dialog';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { ModelOut } from '../../lib/types';

const t = strings.chat;

function modelLabel(modelId: string, models: ModelOut[]): string {
  return models.find((m) => m.id === modelId)?.label ?? modelId;
}

/**
 * Contrôle du mode duel (US4). Hors duel : bouton « Duel » ouvrant le choix du second
 * modèle. En duel : badge « A vs B » + bouton pour quitter. Le modèle courant de la
 * conversation est la branche A ; l'utilisateur choisit B (différent de A).
 */
export function DuelControl({
  models,
  currentModelId,
  duelModelId,
  disabled,
  onStart,
  onCancel,
}: {
  models: ModelOut[];
  currentModelId: string;
  duelModelId: string | null;
  disabled?: boolean;
  onStart: (modelId: string) => void;
  onCancel: () => void;
}) {
  const [open, setOpen] = useState(false);

  // Modèles disponibles autres que le modèle courant (branche A).
  const candidates = useMemo(
    () => models.filter((m) => m.available && m.id !== currentModelId),
    [models, currentModelId],
  );

  if (duelModelId) {
    return (
      <div className="inline-flex items-center gap-1.5">
        <Badge tone="accent">
          {t.duelActiveBadge(modelLabel(currentModelId, models), modelLabel(duelModelId, models))}
        </Badge>
        <button
          type="button"
          aria-label={t.duelCancel}
          onClick={onCancel}
          disabled={disabled}
          className="inline-flex size-7 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-text-primary disabled:opacity-55"
        >
          <XIcon size={14} />
        </button>
      </div>
    );
  }

  return (
    <>
      <button
        type="button"
        aria-label={t.duelLabel}
        disabled={disabled}
        onClick={() => setOpen(true)}
        className={cn(
          'inline-flex h-8 items-center gap-1.5 rounded-sm border border-border bg-surface-1 px-2.5 text-sm text-text-secondary',
          'transition-colors duration-150 hover:border-border-strong hover:text-text-primary',
          'disabled:cursor-not-allowed disabled:opacity-55',
        )}
      >
        <SwordsIcon size={14} />
        {t.duel}
      </button>

      {open && (
        <Dialog open onOpenChange={setOpen}>
          <DialogContent>
            <DialogTitle>{t.duelPickTitle}</DialogTitle>
            <DialogDescription>{t.duelPickDescription}</DialogDescription>
            <div className="mt-4 flex max-h-72 flex-col gap-1 overflow-y-auto">
              {candidates.length === 0 ? (
                <p className="py-6 text-center text-sm text-text-muted">{t.duelSameModel}</p>
              ) : (
                candidates.map((model) => (
                  <button
                    key={model.id}
                    type="button"
                    onClick={() => {
                      onStart(model.id);
                      setOpen(false);
                    }}
                    className={cn(
                      'flex items-center gap-2 rounded-sm px-3 py-2 text-left text-base',
                      'transition-colors duration-150 hover:bg-surface-2',
                    )}
                  >
                    <span className="flex-1 font-medium text-text-primary">{model.label}</span>
                    <span className="text-xs uppercase tracking-wide text-text-muted">
                      {model.provider}
                    </span>
                  </button>
                ))
              )}
            </div>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
