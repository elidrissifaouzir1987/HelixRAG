import { GlobeIcon } from '../../components/icons';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';

const t = strings.chat;

/**
 * Interrupteur « Recherche web » de l'en-tête de conversation (005-web-agentique, FR-012).
 *
 * Switch accessible (`role="switch"` + `aria-checked`) → PATCH `web_enabled`. Désactivé
 * par défaut (vie privée d'abord). Quand actif, un badge « Web » (icône globe) le signale
 * visuellement. Le libellé annonce l'état courant, le titre porte l'explication.
 */
export function WebToggle({
  enabled,
  disabled,
  onToggle,
}: {
  enabled: boolean;
  disabled?: boolean;
  onToggle: (next: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={enabled}
      aria-label={enabled ? t.webToggleOn : t.webToggleOff}
      title={t.webToggleTooltip}
      disabled={disabled}
      onClick={() => onToggle(!enabled)}
      className={cn(
        'inline-flex h-8 items-center gap-1.5 rounded-sm border px-2.5 text-sm',
        'transition-colors duration-150 hover:border-border-strong',
        'disabled:cursor-not-allowed disabled:opacity-55',
        enabled
          ? 'border-web/40 bg-web-soft text-web'
          : 'border-border bg-surface-1 text-text-secondary',
      )}
    >
      <GlobeIcon size={14} className="shrink-0" />
      <span className="hidden sm:inline">{t.webToggleLabel}</span>
      {/* Rail du switch : pastille à droite quand actif. */}
      <span
        aria-hidden="true"
        className={cn(
          'relative ml-0.5 inline-flex h-4 w-7 shrink-0 items-center rounded-full transition-colors duration-150',
          enabled ? 'bg-web' : 'bg-border-strong',
        )}
      >
        <span
          className={cn(
            'inline-block size-3 rounded-full bg-surface-1 shadow-sm transition-transform duration-150',
            enabled ? 'translate-x-3.5' : 'translate-x-0.5',
          )}
        />
      </span>
    </button>
  );
}
