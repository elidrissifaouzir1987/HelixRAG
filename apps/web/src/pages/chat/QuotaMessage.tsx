import { formatDate, formatUsd } from '../../lib/format';
import { strings } from '../../lib/strings';
import type { QuotaExceeded } from '../../lib/types';

const t = strings.chat.quota;

/** Icône « plafond atteint » : jauge pleine (avertissement sobre). */
function QuotaIcon() {
  return (
    <svg width={16} height={16} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M8 1.5 14.5 13H1.5L8 1.5Z"
        stroke="currentColor"
        strokeWidth={1.4}
        strokeLinejoin="round"
      />
      <path d="M8 6.5v3.2" stroke="currentColor" strokeWidth={1.4} strokeLinecap="round" />
      <circle cx="8" cy="11.4" r="0.85" fill="currentColor" />
    </svg>
  );
}

/**
 * Message dédié affiché dans le fil quand la garde de quota renvoie 402 quota_exceeded
 * (006-admin-packaging). Plutôt qu'un toast générique : plafond, consommé, échéance
 * datée, et suggestion de passer sur un modèle local (gratuit, jamais bloqué).
 */
export function QuotaMessage({ quota }: { quota: QuotaExceeded }) {
  // resets_at non parseable → formatDate renvoie '' et « le  » resterait suspendu.
  const resetsDate = formatDate(quota.resets_at);
  return (
    <div className="flex flex-col" role="alert">
      <span className="mb-1 text-xs font-medium uppercase tracking-wide text-text-muted">
        {strings.chat.assistantLabel}
      </span>
      <div className="rounded-md border border-warning/40 bg-warning-soft px-4 py-3.5">
        <p className="flex items-center gap-2 text-base font-semibold text-warning">
          <QuotaIcon />
          {t.title}
        </p>
        <p className="mt-1.5 text-base text-text-secondary">{t.description}</p>

        <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1.5 text-sm sm:grid-cols-3">
          <div>
            <dt className="text-text-muted">{t.limitLabel}</dt>
            <dd className="font-medium text-text-primary">{formatUsd(quota.limit_usd)}</dd>
          </div>
          <div>
            <dt className="text-text-muted">{t.spentLabel}</dt>
            <dd className="font-medium text-text-primary">{formatUsd(quota.spent_usd)}</dd>
          </div>
          {resetsDate ? (
            <div>
              <dt className="text-text-muted">{t.resetsLabel}</dt>
              <dd className="font-medium text-text-primary">{t.resetsValue(resetsDate)}</dd>
            </div>
          ) : null}
        </dl>

        <p className="mt-3 border-t border-warning/25 pt-3 text-sm text-text-secondary">
          {t.localSuggestion}
        </p>
      </div>
    </div>
  );
}
