import { useState } from 'react';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import { getCurrentTheme, setTheme } from '../../lib/theme';
import type { Theme } from '../../lib/theme';
import { MoonIcon, SunIcon } from '../icons';

/** Bascule clair/sombre, persistée dans localStorage (« omniscia-theme »). */
export function ThemeToggle({ className }: { className?: string }) {
  const [theme, setThemeState] = useState<Theme>(() => getCurrentTheme());
  const isDark = theme === 'dark';
  const label = isDark ? strings.theme.toLight : strings.theme.toDark;

  const toggle = () => {
    const next: Theme = isDark ? 'light' : 'dark';
    setTheme(next);
    setThemeState(next);
  };

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className={cn(
        'inline-flex size-8 shrink-0 items-center justify-center rounded-sm text-text-secondary',
        'transition-colors duration-150 hover:bg-surface-2 hover:text-text-primary',
        className,
      )}
    >
      {isDark ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}
