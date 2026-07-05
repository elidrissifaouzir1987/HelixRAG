import { cn } from '../../lib/cn';

/** Bloc de chargement pulsé, aria-hidden (les états de chargement globaux portent le rôle). */
export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      data-testid="skeleton"
      aria-hidden="true"
      className={cn('animate-pulse rounded-sm bg-surface-2', className)}
    />
  );
}
