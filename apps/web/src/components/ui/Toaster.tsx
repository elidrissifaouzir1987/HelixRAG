import * as ToastPrimitive from '@radix-ui/react-toast';
import { create } from 'zustand';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import { XIcon } from '../icons';

export type ToastVariant = 'default' | 'success' | 'danger';

export interface ToastInput {
  title: string;
  description?: string;
  variant?: ToastVariant;
}

interface ToastItem extends Required<Pick<ToastInput, 'title' | 'variant'>> {
  id: number;
  description?: string;
}

interface ToastStore {
  toasts: ToastItem[];
  push: (toast: ToastInput) => void;
  dismiss: (id: number) => void;
}

let nextToastId = 0;

const useToastStore = create<ToastStore>((set) => ({
  toasts: [],
  push: (input) =>
    set((state) => ({
      toasts: [
        ...state.toasts,
        { id: ++nextToastId, title: input.title, description: input.description, variant: input.variant ?? 'default' },
      ],
    })),
  dismiss: (id) => set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
}));

/** Hook composant : `const { toast } = useToast()`. */
export function useToast() {
  const push = useToastStore((state) => state.push);
  return { toast: push };
}

/** Version impérative, pratique dans les callbacks de mutation. */
export function toast(input: ToastInput): void {
  useToastStore.getState().push(input);
}

const dotByVariant: Record<ToastVariant, string> = {
  default: 'bg-accent',
  success: 'bg-success',
  danger: 'bg-danger',
};

/** Zone de notifications Radix Toast, non intrusive (bas-droite). */
export function Toaster() {
  const toasts = useToastStore((state) => state.toasts);
  const dismiss = useToastStore((state) => state.dismiss);

  return (
    <ToastPrimitive.Provider swipeDirection="right" duration={5000}>
      {toasts.map((item) => (
        <ToastPrimitive.Root
          key={item.id}
          onOpenChange={(open) => {
            if (!open) dismiss(item.id);
          }}
          className={cn(
            'toast-root pointer-events-auto flex items-start gap-3 rounded-md border border-border bg-surface-1 p-4 shadow-md',
          )}
        >
          <span
            aria-hidden="true"
            className={cn('mt-1.5 size-2 shrink-0 rounded-full', dotByVariant[item.variant])}
          />
          <div className="min-w-0 flex-1">
            <ToastPrimitive.Title className="text-base font-medium text-text-primary">
              {item.title}
            </ToastPrimitive.Title>
            {item.description && (
              <ToastPrimitive.Description className="mt-0.5 text-sm text-text-secondary">
                {item.description}
              </ToastPrimitive.Description>
            )}
          </div>
          <ToastPrimitive.Close
            aria-label={strings.common.close}
            className="inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-text-primary"
          >
            <XIcon size={14} />
          </ToastPrimitive.Close>
        </ToastPrimitive.Root>
      ))}
      <ToastPrimitive.Viewport className="fixed bottom-4 right-4 z-60 flex w-90 max-w-[calc(100vw-2rem)] flex-col gap-2 outline-none" />
    </ToastPrimitive.Provider>
  );
}
