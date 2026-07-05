import { useMemo } from 'react';
import { ChevronDownIcon } from '../../components/icons';
import { Badge } from '../../components/ui/Badge';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '../../components/ui/DropdownMenu';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { ModelOut, ModelTier } from '../../lib/types';

const t = strings.chat;

/** Le fournisseur local (Ollama) est présélectionné à la création (US1, FR-005). */
export const LOCAL_PROVIDER = 'local';

/** Ordre d'affichage : local d'abord (mise en avant du parcours sans clé). */
const PROVIDER_ORDER = ['local', 'anthropic', 'openai', 'google'];

function providerRank(provider: string): number {
  const index = PROVIDER_ORDER.indexOf(provider);
  return index === -1 ? PROVIDER_ORDER.length : index;
}

const tierTone: Record<ModelTier, 'success' | 'warning' | 'neutral'> = {
  low: 'neutral',
  medium: 'warning',
  high: 'success',
};

function TierBadges({ model }: { model: ModelOut }) {
  return (
    <span className="flex flex-wrap items-center gap-1">
      <Badge tone={tierTone[model.quality]}>
        {t.tierLabels.quality} {t.tierValues[model.quality]}
      </Badge>
      <Badge tone={tierTone[model.speed]}>
        {t.tierLabels.speed} {t.tierValues[model.speed]}
      </Badge>
      <Badge tone="neutral">
        {t.tierLabels.price} {t.tierValues[model.price_in <= 0 ? 'low' : model.price_out > 5 ? 'high' : 'medium']}
      </Badge>
    </span>
  );
}

export function ModelSelector({
  models,
  selectedId,
  onSelect,
  disabled,
}: {
  models: ModelOut[];
  selectedId: string;
  onSelect: (modelId: string) => void;
  disabled?: boolean;
}) {
  const grouped = useMemo(() => {
    const byProvider = new Map<string, ModelOut[]>();
    for (const model of models) {
      const list = byProvider.get(model.provider) ?? [];
      list.push(model);
      byProvider.set(model.provider, list);
    }
    return [...byProvider.entries()].sort((a, b) => providerRank(a[0]) - providerRank(b[0]));
  }, [models]);

  const selected = models.find((m) => m.id === selectedId) ?? null;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          disabled={disabled}
          aria-label={t.modelSelectorLabel}
          className={cn(
            'inline-flex h-8 items-center gap-1.5 rounded-sm border border-border bg-surface-1 px-2.5 text-sm text-text-primary',
            'transition-colors duration-150 hover:border-border-strong',
            'disabled:cursor-not-allowed disabled:opacity-55',
          )}
        >
          <span className="text-text-muted">{t.modelLabel}</span>
          <span className="font-medium">{selected?.label ?? t.noModels}</span>
          {selected?.provider === LOCAL_PROVIDER && <Badge tone="accent">{t.localBadge}</Badge>}
          <ChevronDownIcon size={14} className="text-text-muted" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="max-h-[70vh] w-80 overflow-y-auto">
        {grouped.length === 0 ? (
          <p className="px-2.5 py-2 text-sm text-text-muted">{t.noModels}</p>
        ) : (
          grouped.map(([provider, list], groupIndex) => (
            <div key={provider}>
              {groupIndex > 0 && <DropdownMenuSeparator />}
              <DropdownMenuLabel className="uppercase tracking-wide">
                {provider}
              </DropdownMenuLabel>
              {list.map((model) => (
                <DropdownMenuItem
                  key={model.id}
                  disabled={!model.available}
                  onSelect={() => model.available && onSelect(model.id)}
                  className="flex-col items-stretch gap-1 py-2"
                >
                  <span className="flex items-center gap-2">
                    <span
                      className={cn(
                        'flex-1 font-medium',
                        model.id === selectedId && 'text-accent',
                      )}
                    >
                      {model.label}
                    </span>
                    {!model.available && (
                      <span className="text-xs text-text-muted">({t.modelUnavailable})</span>
                    )}
                  </span>
                  <TierBadges model={model} />
                </DropdownMenuItem>
              ))}
            </div>
          ))
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
