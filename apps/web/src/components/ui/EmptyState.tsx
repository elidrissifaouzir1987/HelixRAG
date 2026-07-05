import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';

/** Illustration par défaut : pile de documents stylisée, sobre, aux couleurs du thème. */
function DefaultIllustration() {
  return (
    <svg width="112" height="84" viewBox="0 0 112 84" fill="none" aria-hidden="true">
      <rect
        x="24"
        y="18"
        width="52"
        height="60"
        rx="6"
        className="fill-surface-2 stroke-border-strong"
        transform="rotate(-6 24 18)"
      />
      <rect
        x="36"
        y="12"
        width="52"
        height="64"
        rx="6"
        className="fill-surface-1 stroke-border-strong"
      />
      <path d="M46 28h32M46 38h32M46 48h20" className="stroke-border-strong" strokeWidth="2" strokeLinecap="round" />
      <circle cx="88" cy="16" r="6" className="fill-accent-soft stroke-accent" strokeWidth="1.5" />
    </svg>
  );
}

interface EmptyStateProps {
  title: string;
  description?: string;
  action?: ReactNode;
  illustration?: ReactNode;
  className?: string;
}

export function EmptyState({ title, description, action, illustration, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-border px-6 py-16 text-center',
        className,
      )}
    >
      <div className="mb-3">{illustration ?? <DefaultIllustration />}</div>
      <h2 className="text-lg font-semibold text-text-primary">{title}</h2>
      {description && <p className="max-w-sm text-base text-text-secondary">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
