import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { DocTypeIcon } from '../../components/DocTypeIcon';
import { ExternalLinkIcon, XIcon } from '../../components/icons';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Skeleton } from '../../components/ui/Skeleton';
import { toast } from '../../components/ui/Toaster';
import { api } from '../../lib/api';
import { formatTimecode } from '../../lib/format';
import { strings } from '../../lib/strings';
import type { EntityMention, GraphNode } from '../../lib/types';
import { setChatDraft } from './chatDraft';
import { ContradictionsView } from './ContradictionsView';
import { RelatedView } from './RelatedView';
import { TimelineView } from './TimelineView';

const t = strings.graph;

type PanelView = 'details' | 'timeline' | 'related' | 'contradictions';

function MentionCard({ mention }: { mention: EntityMention }) {
  const anchor: string[] = [];
  if (mention.section_path.length > 0) anchor.push(mention.section_path.join(' › '));
  if (mention.page != null) anchor.push(`Page ${mention.page}`);
  if (mention.t0 != null) anchor.push(formatTimecode(mention.t0));

  return (
    <li>
      <Link
        to={`/library/${mention.document_id}`}
        aria-label={t.openMention}
        className="block rounded-md border border-border bg-surface-1 px-3 py-2 transition-colors hover:border-border-strong hover:bg-surface-2"
      >
        <p className="line-clamp-2 text-sm text-text-secondary">{mention.snippet}</p>
        <p className="mt-1 text-xs text-text-muted">
          {mention.document_title}
          {anchor.length > 0 && <span> · {anchor.join(' · ')}</span>}
        </p>
      </Link>
    </li>
  );
}

/** Détails d'un nœud entité : kind, alias, degré, mentions ancrées, documents liés. */
function EntityDetails({
  node,
  onTimeline,
  onMap,
}: {
  node: GraphNode;
  onTimeline: () => void;
  onMap: () => void;
}) {
  const navigate = useNavigate();
  const query = useQuery({
    queryKey: ['entity', node.id],
    queryFn: () => api.getEntity(node.id),
  });

  const handleAsk = () => {
    setChatDraft(t.askDraftPrefill(node.label));
    navigate('/chat');
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={onTimeline}>
            {t.actionTimeline}
          </Button>
          <Button size="sm" variant="ghost" onClick={onMap}>
            {t.actionMap}
          </Button>
          <Button size="sm" variant="ghost" onClick={handleAsk}>
            {t.actionAsk}
          </Button>
        </div>
      </div>

      {query.isPending ? (
        <div role="status" aria-label={strings.common.loading} className="flex flex-col gap-3">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-16 w-full rounded-lg" />
          <Skeleton className="h-16 w-full rounded-lg" />
        </div>
      ) : query.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-danger/40 bg-danger-soft px-4 py-3">
          <p className="text-sm text-danger">{t.panelLoadError}</p>
          <Button variant="ghost" size="sm" onClick={() => void query.refetch()}>
            {strings.common.retry}
          </Button>
        </div>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-0.5">
              <dt className="text-xs font-medium uppercase tracking-wider text-text-muted">
                {t.entityKindLabel}
              </dt>
              <dd className="text-sm text-text-primary">
                {t.entityKinds[query.data.entity.kind] ?? query.data.entity.kind}
              </dd>
            </div>
            <div className="flex flex-col gap-0.5">
              <dt className="text-xs font-medium uppercase tracking-wider text-text-muted">
                {t.entityDegreeLabel}
              </dt>
              <dd className="text-sm text-text-primary">
                {t.entityDegreeValue(query.data.entity.degree)}
              </dd>
            </div>
            {query.data.entity.aliases.length > 0 && (
              <div className="col-span-2 flex flex-col gap-1">
                <dt className="text-xs font-medium uppercase tracking-wider text-text-muted">
                  {t.entityAliasesLabel}
                </dt>
                <dd className="flex flex-wrap gap-1.5">
                  {query.data.entity.aliases.map((alias) => (
                    <Badge key={alias} tone="neutral">
                      {alias}
                    </Badge>
                  ))}
                </dd>
              </div>
            )}
          </dl>

          <section className="flex flex-col gap-2">
            <h4 className="text-sm font-semibold text-text-primary">{t.mentionsTitle}</h4>
            {query.data.mentions.length === 0 ? (
              <p className="text-sm text-text-muted">{t.noMentions}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {query.data.mentions.map((mention) => (
                  <MentionCard key={mention.chunk_id} mention={mention} />
                ))}
              </ul>
            )}
          </section>

          <section className="flex flex-col gap-2">
            <h4 className="text-sm font-semibold text-text-primary">{t.linkedDocumentsTitle}</h4>
            {query.data.documents.length === 0 ? (
              <p className="text-sm text-text-muted">{t.noLinkedDocuments}</p>
            ) : (
              <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface-1">
                {query.data.documents.map((document) => (
                  <li key={document.id} className="flex items-center gap-3 px-3 py-2">
                    <DocTypeIcon docType={document.doc_type} />
                    <Link
                      to={`/library/${document.id}`}
                      className="min-w-0 flex-1 truncate text-sm font-medium text-text-primary hover:text-accent hover:underline"
                    >
                      {document.title}
                    </Link>
                    <span className="shrink-0 text-xs text-text-muted">
                      {t.mentionCount(document.mention_count)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}

/** Détails d'un nœud document : titre/type + ouvrir Bibliothèque, liés, contradictions. */
function DocumentDetails({
  node,
  onRelated,
  onContradictions,
}: {
  node: GraphNode;
  onRelated: () => void;
  onContradictions: () => void;
}) {
  return (
    <div className="flex flex-col gap-5">
      <dl className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-0.5">
          <dt className="text-xs font-medium uppercase tracking-wider text-text-muted">
            {t.documentTypeLabel}
          </dt>
          <dd className="text-sm text-text-primary">
            {node.doc_type ? strings.docTypes[node.doc_type] : '—'}
          </dd>
        </div>
      </dl>
      <div className="flex flex-wrap gap-2">
        <Link
          to={`/library/${node.id}`}
          className="inline-flex h-8 select-none items-center justify-center gap-1.5 rounded-sm bg-accent px-3 text-sm font-medium text-on-accent shadow-sm transition-colors hover:bg-accent-hover"
        >
          <ExternalLinkIcon size={14} />
          {t.actionOpenLibrary}
        </Link>
        <Button size="sm" variant="ghost" onClick={onRelated}>
          {t.actionRelated}
        </Button>
        <Button size="sm" variant="ghost" onClick={onContradictions}>
          {t.actionContradictions}
        </Button>
      </div>
    </div>
  );
}

interface NodePanelProps {
  node: GraphNode;
  onClose: () => void;
  /** Recentre le graphe sur ce nœud (action « Carte », US2 FR-005). */
  onFocusNode: (nodeId: string) => void;
}

/**
 * Panneau latéral du nœud sélectionné (FR-003). Échap ferme. Contient une pile de
 * vues : détails → chronologie / carte / documents liés / contradictions.
 */
export function NodePanel({ node, onClose, onFocusNode }: NodePanelProps) {
  const [view, setView] = useState<PanelView>('details');

  // Réinitialise sur la vue détails quand le nœud change.
  useEffect(() => {
    setView('details');
  }, [node.id]);

  // Échap ferme le panneau (comme les dialogs Radix du reste de l'app).
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const isEntity = node.kind === 'entity';

  return (
    <aside
      aria-label={t.panelLabel}
      className="flex h-full w-full flex-col overflow-hidden border-l border-border bg-canvas sm:w-96"
    >
      <header className="flex items-start gap-2 border-b border-border px-4 py-3">
        {isEntity ? (
          <Badge tone="accent" className="mt-0.5 shrink-0">
            {t.entityKinds[node.entity_kind ?? 'other'] ?? node.entity_kind}
          </Badge>
        ) : (
          node.doc_type && <DocTypeIcon docType={node.doc_type} />
        )}
        <h2 className="min-w-0 flex-1 text-base font-semibold text-text-primary">{node.label}</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t.panelClose}
          className="inline-flex size-7 shrink-0 items-center justify-center rounded-sm text-text-muted transition-colors hover:bg-surface-2 hover:text-text-primary"
        >
          <XIcon />
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {view === 'timeline' ? (
          <TimelineView entityId={node.id} onBack={() => setView('details')} />
        ) : view === 'related' ? (
          <RelatedView documentId={node.id} onBack={() => setView('details')} />
        ) : view === 'contradictions' ? (
          <ContradictionsView documentId={node.id} onBack={() => setView('details')} />
        ) : isEntity ? (
          <EntityDetails
            node={node}
            onTimeline={() => setView('timeline')}
            onMap={() => {
              onFocusNode(node.id);
              toast({ title: t.mapRecentered(node.label), variant: 'success' });
            }}
          />
        ) : (
          <DocumentDetails
            node={node}
            onRelated={() => setView('related')}
            onContradictions={() => setView('contradictions')}
          />
        )}
      </div>
    </aside>
  );
}
