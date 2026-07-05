import { forwardRef } from 'react';
import type { InputHTMLAttributes } from 'react';
import { cn } from '../../lib/cn';

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className, ...props }, ref) {
    return (
      <input
        ref={ref}
        className={cn(
          'h-9 w-full rounded-sm border border-border bg-surface-1 px-3 text-base text-text-primary',
          'placeholder:text-text-muted',
          'transition-[border-color,box-shadow] duration-150 ease-smooth',
          'hover:border-border-strong',
          'focus:border-accent focus:outline-none focus:ring-2 focus:ring-ring/25',
          'aria-invalid:border-danger aria-invalid:focus:ring-danger/25',
          'disabled:cursor-not-allowed disabled:opacity-55',
          className,
        )}
        {...props}
      />
    );
  },
);
