import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { DocTypeIcon } from '../../../components/DocTypeIcon';
import { ExternalLinkIcon, XIcon } from '../../../components/icons';
import { strings } from '../../../lib/strings';
import type { CitationOut } from '../../../lib/types';
import { PdfViewer } from './PdfViewer';
import { ChunksTextViewer } from './ChunksTextViewer';
import { TextAnchorViewer } from './TextAnchorViewer';
import { TranscriptViewer } from './TranscriptViewer';

const t = strings.viewer;

/** Sélectionne la visionneuse selon le type de document du passage cité. */
function ViewerBody({ citation }: { citation: CitationOut }) {
  switch (citation.doc_type) {
    case 'pdf':
      return <PdfViewer citation={citation} />;
    case 'audio':
    case 'video':
      return <TranscriptViewer citation={citation} />;
    case 'office':
    case 'image':
      // Fichier brut binaire (docx/pptx/xlsx = zip, image) : on montre la vue texte
      // ancrée issue de l'ingestion (passages), jamais le blob.
      return <ChunksTextViewer citation={citation} />;
    // text / code / markdown → texte brut du fichier avec ancrage.
    default:
      return <TextAnchorViewer citation={citation} />;
  }
}

/**
 * Panneau viewer ancré (US4) : superpose la conversation sur un overlay latéral droit,
 * ouvre le document au passage cité. Échap ferme, retour fluide à la conversation.
 */
export function SourceViewer({
  citation,
  onClose,
}: {
  citation: CitationOut;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-40 flex" role="dialog" aria-modal="true" aria-label={t.title}>
      {/* Voile cliquable : ferme le viewer, laisse voir la conversation en dessous. */}
      <button
        type="button"
        aria-label={t.close}
        onClick={onClose}
        className="viewer-overlay flex-1 bg-black/40 backdrop-blur-[1px]"
      />

      <aside className="flex h-full w-[min(56rem,80vw)] shrink-0 flex-col border-l border-border bg-canvas shadow-md">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border px-4">
          <DocTypeIcon docType={citation.doc_type} size={16} />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-sm font-semibold text-text-primary">
              {citation.document_title}
            </h2>
            <p className="truncate text-xs text-text-muted">
              {strings.docTypes[citation.doc_type]} · {t.versionLabel(citation.version_no)}
            </p>
          </div>
          <Link
            to={`/library/${citation.document_id}`}
            className="inline-flex items-center gap-1 text-xs text-accent hover:underline"
          >
            {t.openInLibrary}
            <ExternalLinkIcon size={12} />
          </Link>
          <button
            type="button"
            aria-label={t.close}
            onClick={onClose}
            className="inline-flex size-8 items-center justify-center rounded-sm text-text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-text-primary"
          >
            <XIcon size={16} />
          </button>
        </header>

        <div className="min-h-0 flex-1">
          <ViewerBody citation={citation} />
        </div>
      </aside>
    </div>
  );
}
