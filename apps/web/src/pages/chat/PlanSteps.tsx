import { Spinner } from '../../components/ui/Spinner';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';
import type { SsePlanStep } from '../../lib/types';

const t = strings.chat;

/** Coche (étape terminée avec résultats). */
function CheckIcon() {
  return (
    <svg width={14} height={14} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M3.5 8.5 6.5 11.5 12.5 4.5"
        stroke="currentColor"
        strokeWidth={1.75}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Cercle vide (étape sans résultat). */
function EmptyIcon() {
  return (
    <svg width={14} height={14} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="8" cy="8" r="4.5" stroke="currentColor" strokeWidth={1.5} />
    </svg>
  );
}

/** Croix (étape en erreur). */
function ErrorIcon() {
  return (
    <svg width={14} height={14} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M5 5l6 6M11 5l-6 6"
        stroke="currentColor"
        strokeWidth={1.75}
        strokeLinecap="round"
      />
    </svg>
  );
}

function StepIcon({ status }: { status: SsePlanStep['status'] }) {
  if (status === 'running') return <Spinner size="sm" />;
  if (status === 'done') return <span className="text-accent"><CheckIcon /></span>;
  if (status === 'error') return <span className="text-danger"><ErrorIcon /></span>;
  return <span className="text-text-muted"><EmptyIcon /></span>;
}

/**
 * Bloc « Plan de recherche » d'une recherche approfondie (FR-009) : chaque étape
 * affiche son état (spinner / coche / vide / erreur), son outil, son intitulé et le
 * nombre de passages trouvés. Les étapes arrivent au fil des événements `plan_step`.
 */
export function PlanSteps({ steps }: { steps: SsePlanStep[] }) {
  if (steps.length === 0) return null;
  return (
    <div className="flex flex-col gap-2 rounded-md border border-border bg-surface-1 px-3.5 py-3">
      <p className="text-xs font-medium uppercase tracking-wide text-text-muted">
        {t.planTitle}
      </p>
      <ol className="flex flex-col gap-1.5">
        {steps.map((step) => (
          <li key={step.index} className="flex items-center gap-2.5 text-sm">
            <span className="inline-flex size-4 shrink-0 items-center justify-center">
              <StepIcon status={step.status} />
            </span>
            <span className="min-w-0 flex-1 truncate text-text-primary">
              <span className="text-text-muted">{t.planTools[step.tool] ?? step.tool} · </span>
              {step.label}
            </span>
            <span
              className={cn(
                'shrink-0 text-xs',
                step.status === 'error' ? 'text-danger' : 'text-text-muted',
              )}
            >
              {step.status === 'running'
                ? t.planStatus.running
                : step.status === 'error'
                  ? t.planStatus.error
                  : t.planFound(step.found ?? 0)}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
