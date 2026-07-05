import { forwardRef } from 'react';
import type { SelectHTMLAttributes } from 'react';
import { cn } from '../../lib/cn';

/** Select natif stylé aux tokens (suffisant pour les besoins du socle). */
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  function Select({ className, children, ...props }, ref) {
    return (
      <select
        ref={ref}
        className={cn(
          'h-9 w-full appearance-none rounded-sm border border-border bg-surface-1 px-3 pr-8 text-base text-text-primary',
          'bg-[url("data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 width=%2712%27 height=%2712%27 viewBox=%270 0 16 16%27 fill=%27none%27 stroke=%27%23888%27 stroke-width=%271.5%27 stroke-linecap=%27round%27 stroke-linejoin=%27round%27%3E%3Cpath d=%27m4 6 4 4 4-4%27/%3E%3C/svg%3E")] bg-[position:right_0.6rem_center] bg-no-repeat',
          'transition-[border-color,box-shadow] duration-150 ease-smooth',
          'hover:border-border-strong',
          'focus:border-accent focus:outline-none focus:ring-2 focus:ring-ring/25',
          'disabled:cursor-not-allowed disabled:opacity-55',
          className,
        )}
        {...props}
      >
        {children}
      </select>
    );
  },
);
