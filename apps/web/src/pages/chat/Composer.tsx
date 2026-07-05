import { useEffect, useRef } from 'react';
import type { KeyboardEvent } from 'react';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';

const t = strings.chat;

/** Icône flèche d'envoi (montante), cohérente avec le jeu d'icônes 16×16. */
function SendIcon() {
  return (
    <svg width={16} height={16} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M8 13V3.5M4.5 7 8 3.5 11.5 7"
        stroke="currentColor"
        strokeWidth={1.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Icône stop (carré plein). */
function StopIcon() {
  return (
    <svg width={16} height={16} viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <rect x="4" y="4" width="8" height="8" rx="1.5" />
    </svg>
  );
}

/** Icône « recherche approfondie » : loupe avec des rayons (exploration multi-étapes). */
function DeepSearchIcon() {
  return (
    <svg width={16} height={16} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="7" cy="7" r="4" stroke="currentColor" strokeWidth={1.5} />
      <path d="m10 10 3 3" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" />
      <path
        d="M7 5v4M5 7h4"
        stroke="currentColor"
        strokeWidth={1.25}
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  streaming,
  disabled,
  deepSearch = false,
  onToggleDeepSearch,
}: {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  streaming: boolean;
  disabled?: boolean;
  /** Mode recherche approfondie armé pour le prochain envoi (persistant par conversation). */
  deepSearch?: boolean;
  onToggleDeepSearch?: (next: boolean) => void;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // Auto-grandissement : la hauteur suit le contenu, plafonnée à ~10 lignes.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  }, [value]);

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Entrée = envoyer ; Maj+Entrée = saut de ligne (comportement natif conservé).
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      if (!streaming && value.trim() && !disabled) onSend();
    }
  };

  const canSend = !streaming && value.trim().length > 0 && !disabled;

  return (
    <div className="border-t border-border bg-canvas px-4 py-3">
      <div className="mx-auto flex max-w-3xl flex-col gap-1.5">
        <div className="flex items-end gap-2 rounded-md border border-border bg-surface-1 p-2 focus-within:border-accent focus-within:ring-2 focus-within:ring-ring/25">
          {onToggleDeepSearch && (
            <button
              type="button"
              onClick={() => onToggleDeepSearch(!deepSearch)}
              disabled={disabled || streaming}
              aria-pressed={deepSearch}
              aria-label={deepSearch ? t.deepSearchOn : t.deepSearchOff}
              title={t.deepSearchHint}
              className={cn(
                'inline-flex size-9 shrink-0 items-center justify-center rounded-sm transition-colors duration-150',
                deepSearch
                  ? 'bg-accent-soft text-accent'
                  : 'text-text-secondary hover:bg-surface-2 hover:text-text-primary',
                'disabled:cursor-not-allowed disabled:opacity-55',
              )}
            >
              <DeepSearchIcon />
            </button>
          )}
          <textarea
            ref={ref}
            value={value}
            rows={1}
            aria-label={t.inputLabel}
            placeholder={t.inputPlaceholder}
            disabled={disabled}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={handleKeyDown}
            className={cn(
              'max-h-60 min-h-9 flex-1 resize-none bg-transparent px-1.5 py-1.5 text-base text-text-primary',
              'placeholder:text-text-muted focus:outline-none',
              'disabled:cursor-not-allowed disabled:opacity-55',
            )}
          />
          {streaming ? (
            <button
              type="button"
              onClick={onStop}
              aria-label={t.stop}
              className="inline-flex size-9 shrink-0 items-center justify-center rounded-sm bg-surface-2 text-text-primary transition-colors duration-150 hover:bg-danger-soft hover:text-danger"
            >
              <StopIcon />
            </button>
          ) : (
            <button
              type="button"
              onClick={onSend}
              disabled={!canSend}
              aria-label={t.send}
              className={cn(
                'inline-flex size-9 shrink-0 items-center justify-center rounded-sm transition-colors duration-150',
                canSend
                  ? 'bg-accent text-on-accent hover:bg-accent-hover'
                  : 'bg-surface-2 text-text-muted',
                'disabled:cursor-not-allowed',
              )}
            >
              <SendIcon />
            </button>
          )}
        </div>
        <p className="flex items-center gap-1.5 px-1 text-xs text-text-muted">
          {deepSearch && onToggleDeepSearch ? (
            <span className="font-medium text-accent">{t.deepSearchOn}</span>
          ) : (
            t.sendHint
          )}
        </p>
      </div>
    </div>
  );
}
