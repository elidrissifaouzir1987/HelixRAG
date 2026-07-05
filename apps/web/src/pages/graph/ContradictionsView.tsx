import { useMutation } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowLeftIcon } from '../../components/icons';
import { Button } from '../../components/ui/Button';
import { api } from '../../lib/api';
import { ApiError } from '../../lib/errors';
import { strings } from '../../lib/strings';
import type { ContradictionsOut, PassageRef } from '../../lib/types';

const t = strings.graph;

function PassageColumn({ label, passage }: { label: string; passage: PassageRef }) {
  const anchor: string[] = [];
  if (passage.section_path && passage.section_path.length > 0) {
    anchor.push(passage.section_path.join(' › '));
  }
  if (passage.page != null) anchor.push(`Page ${passage.page}`);

  return (
    <div className="flex flex-1 flex-col gap-1.5 rounded-md border border-border bg-surface-1 p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-text-muted">{label}</p>
      <Link
        to={`/library/${passage.document_id}`}
        className="text-sm font-medium text-text-primary hover:text-accent hover:underline"
      >
        {passage.document_title}
      </Link>
      <p className="text-sm text-text-secondary">{passage.snippet}</p>
      {anchor.length > 0 && <p className="text-xs text-text-muted">{anchor.join(' · ')}</p>}
    </div>
  );
}

/**
 * Contradictions d'un document (US2, FR-007) : bouton d'analyse (POST), paires
 * de passages côte à côte + justification. Sans modèle configuré, le serveur
 * renvoie 409 `llm_required` → message clair invitant à configurer un modèle.
 */
export function ContradictionsView({
  documentId,
  onBack,
}: {
  documentId: string;
  onBack: () => void;
}) {
  const mutation = useMutation<ContradictionsOut, unknown, void>({
    mutationFn: () => api.getContradictions(documentId),
  });

  const isLlmRequired =
    mutation.error instanceof ApiError && mutation.error.code === 'llm_required';

  return (
    <div className="flex flex-col gap-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 self-start text-sm text-text-secondary hover:text-accent"
      >
        <ArrowLeftIcon size={14} />
        {t.contradictionsBack}
      </button>

      <h3 className="text-lg font-semibold text-text-primary">{t.contradictionsTitle}</h3>
      <p className="text-sm text-text-secondary">{t.contradictionsIntro}</p>

      <Button
        onClick={() => mutation.mutate()}
        loading={mutation.isPending}
        className="self-start"
      >
        {t.contradictionsAnalyze}
      </Button>

      {isLlmRequired ? (
        <div className="rounded-md border border-warning/40 bg-warning-soft px-4 py-3">
          <p className="text-sm text-warning">{t.contradictionsLlmRequired}</p>
        </div>
      ) : mutation.isError ? (
        <p className="text-sm text-danger">{t.contradictionsLoadError}</p>
      ) : mutation.isSuccess ? (
        mutation.data.pairs.length === 0 ? (
          <p className="text-sm text-text-muted">{t.contradictionsEmpty}</p>
        ) : (
          <div className="flex flex-col gap-4">
            <p className="text-xs text-text-muted">
              {t.contradictionsJudged(mutation.data.judged_candidates)}
            </p>
            {mutation.data.pairs.map((pair, index) => (
              <div
                key={`${pair.a.chunk_id}-${pair.b.chunk_id}-${index}`}
                className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2/60 p-3"
              >
                <div className="flex flex-col gap-3 sm:flex-row">
                  <PassageColumn label={t.contradictionPassageA} passage={pair.a} />
                  <PassageColumn label={t.contradictionPassageB} passage={pair.b} />
                </div>
                <div className="rounded-md bg-danger-soft/50 px-3 py-2">
                  <p className="text-xs font-medium uppercase tracking-wide text-danger">
                    {t.contradictionJustification}
                  </p>
                  <p className="mt-0.5 text-sm text-text-secondary">{pair.justification}</p>
                </div>
              </div>
            ))}
          </div>
        )
      ) : null}
    </div>
  );
}
