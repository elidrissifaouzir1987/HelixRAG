import { useEffect, useRef, useState } from 'react';
import { Spinner } from '../../../components/ui/Spinner';
import { fetchBlob } from '../../../lib/api';
import { errorMessage } from '../../../lib/errors';
import { cn } from '../../../lib/cn';
import { strings } from '../../../lib/strings';
import type { CitationOut } from '../../../lib/types';

const t = strings.viewer;

/** Normalise pour la recherche de l'extrait dans le texte brut. */
function normalize(text: string): string {
  return text.replace(/\s+/g, ' ').trim();
}

/**
 * Visionneuse texte/markdown/code (US4). Charge le blob brut et met en évidence la
 * section correspondant au chunk cité : on repère l'extrait (snippet) dans le texte
 * et on l'enveloppe d'un <mark>. À défaut, on affiche le fichier scrollé en haut avec
 * le bandeau « section citée ».
 */
export function TextAnchorViewer({ citation }: { citation: CitationOut }) {
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState<string | null>(null);
  const [content, setContent] = useState('');
  const [matchIndex, setMatchIndex] = useState<number | null>(null);
  const markRef = useRef<HTMLElement>(null);

  useEffect(() => {
    let cancelled = false;
    async function run() {
      setStatus('loading');
      setError(null);
      try {
        const blob = await fetchBlob(citation.document_id, citation.version_no);
        if (cancelled) return;
        const text = await blob.text();
        if (cancelled) return;
        setContent(text);
        // Repère l'extrait cité pour l'entourer d'un <mark> (recherche tolérante).
        const needle = normalize(citation.snippet);
        const haystack = normalize(text);
        const at = needle ? haystack.indexOf(needle) : -1;
        // On retrouve la position dans le texte d'origine via un index approché : on
        // recherche le premier mot significatif de l'extrait dans le texte brut.
        if (at >= 0) {
          const firstWords = citation.snippet.trim().split(/\s+/).slice(0, 4).join(' ');
          setMatchIndex(text.indexOf(firstWords));
        } else {
          setMatchIndex(null);
        }
        setStatus('ready');
      } catch (err) {
        if (cancelled) return;
        setError(errorMessage(err));
        setStatus('error');
      }
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [citation.document_id, citation.version_no, citation.snippet]);

  useEffect(() => {
    if (status === 'ready' && markRef.current) {
      requestAnimationFrame(() => {
        markRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      });
    }
  }, [status]);

  if (status === 'loading') {
    return (
      <div className="flex h-full items-center justify-center gap-2 text-text-muted">
        <Spinner size="sm" />
        {t.loading}
      </div>
    );
  }

  if (status === 'error') {
    return (
      <div className="flex h-full items-center justify-center px-6 text-center text-sm text-danger">
        {error ?? t.loadError}
      </div>
    );
  }

  const section = citation.section_path.length > 0 ? citation.section_path.join(' › ') : null;

  // Découpe le texte autour de l'extrait pour n'entourer QUE la portion citée.
  let before = content;
  let matched = '';
  let after = '';
  if (matchIndex != null && matchIndex >= 0) {
    const firstWords = citation.snippet.trim().split(/\s+/).slice(0, 4).join(' ');
    const end = matchIndex + Math.max(firstWords.length, Math.min(citation.snippet.length, 400));
    before = content.slice(0, matchIndex);
    matched = content.slice(matchIndex, Math.min(end, content.length));
    after = content.slice(Math.min(end, content.length));
  }

  return (
    <div className="flex h-full flex-col">
      {section && (
        <div className="shrink-0 border-b border-border bg-warning-soft/60 px-4 py-2.5">
          <p className="text-xs font-medium uppercase tracking-wide text-warning">
            {t.textAnchorLabel}
          </p>
          <p className="mt-0.5 truncate text-sm text-text-secondary">{section}</p>
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-auto bg-surface-2 p-4">
        <pre className="whitespace-pre-wrap break-words font-mono text-sm leading-relaxed text-text-primary">
          {matched ? (
            <>
              {before}
              <mark
                ref={markRef}
                className={cn('rounded-sm bg-warning/35 px-0.5 text-text-primary')}
              >
                {matched}
              </mark>
              {after}
            </>
          ) : (
            content
          )}
        </pre>
      </div>
    </div>
  );
}
