import { useEffect, useRef, useState } from 'react';
import { fetchBlob } from '../../../lib/api';
import { errorMessage } from '../../../lib/errors';
import { Spinner } from '../../../components/ui/Spinner';
import { strings } from '../../../lib/strings';
import type { CitationOut } from '../../../lib/types';

const t = strings.viewer;

/**
 * Visionneuse PDF ancrée (US4, FR-011). pdfjs-dist est LOURD (~1 Mo) donc importé
 * dynamiquement à l'ouverture du viewer uniquement. On rend la page citée + une page
 * de contexte de chaque côté, puis on tente de surligner le texte du passage via la
 * couche texte (text layer). Si le surlignage précis échoue, on garde un bandeau
 * « passage cité » avec l'extrait — le contrat exige au minimum le scroll à la page.
 */

type PdfModule = typeof import('pdfjs-dist');

let pdfLibPromise: Promise<PdfModule> | null = null;

async function loadPdfLib(): Promise<PdfModule> {
  pdfLibPromise ??= (async () => {
    const lib = await import('pdfjs-dist');
    // Le worker pdfjs est servi en tant qu'URL par Vite (?url) : import paresseux.
    const workerUrl = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default;
    lib.GlobalWorkerOptions.workerSrc = workerUrl;
    return lib;
  })();
  return pdfLibPromise;
}

/** Normalise un extrait pour la comparaison de surlignage (espaces, casse). */
function normalize(text: string): string {
  return text.replace(/\s+/g, ' ').trim().toLowerCase();
}

export function PdfViewer({ citation }: { citation: CitationOut }) {
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState<string | null>(null);
  const [highlightFailed, setHighlightFailed] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const citedPageRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    const objectUrls: string[] = [];

    async function run() {
      setStatus('loading');
      setError(null);
      setHighlightFailed(false);
      try {
        const [lib, blob] = await Promise.all([
          loadPdfLib(),
          fetchBlob(citation.document_id, citation.version_no),
        ]);
        if (cancelled) return;
        const data = new Uint8Array(await blob.arrayBuffer());
        const pdf = await lib.getDocument({ data }).promise;
        if (cancelled) return;

        const citedPage = citation.page ?? 1;
        // Page citée + voisines (contexte), bornées au document.
        const pages = [citedPage - 1, citedPage, citedPage + 1].filter(
          (n) => n >= 1 && n <= pdf.numPages,
        );

        const container = containerRef.current;
        if (!container) return;
        container.replaceChildren();

        const target = normalize(citation.snippet);
        let anyHighlight = false;

        for (const pageNumber of pages) {
          const page = await pdf.getPage(pageNumber);
          if (cancelled) return;
          const viewport = page.getViewport({ scale: 1.4 });

          const wrapper = document.createElement('div');
          wrapper.className =
            'relative mx-auto mb-4 w-fit rounded-md border border-border bg-white shadow-sm';
          wrapper.dataset.page = String(pageNumber);

          const canvas = document.createElement('canvas');
          canvas.width = viewport.width;
          canvas.height = viewport.height;
          canvas.className = 'block max-w-full';
          const ctx = canvas.getContext('2d');
          if (!ctx) continue;
          wrapper.appendChild(canvas);

          await page.render({ canvasContext: ctx, viewport }).promise;
          if (cancelled) return;

          // Surlignage : on projette les items de la couche texte dont le contenu
          // recoupe l'extrait cité, en dessinant des rectangles semi-transparents.
          if (pageNumber === citedPage && target) {
            try {
              const textContent = await page.getTextContent();
              const overlay = document.createElement('div');
              overlay.className = 'pointer-events-none absolute inset-0';
              for (const item of textContent.items) {
                if (!('str' in item) || !item.str.trim()) continue;
                if (!target.includes(normalize(item.str)) && !normalize(item.str).includes(target.slice(0, 24))) {
                  continue;
                }
                const tx = lib.Util.transform(viewport.transform, item.transform);
                const fontHeight = Math.hypot(tx[2], tx[3]);
                const mark = document.createElement('span');
                mark.className = 'absolute rounded-sm bg-warning/35';
                mark.style.left = `${tx[4]}px`;
                mark.style.top = `${tx[5] - fontHeight}px`;
                mark.style.width = `${item.width * viewport.scale}px`;
                mark.style.height = `${fontHeight * 1.1}px`;
                overlay.appendChild(mark);
                anyHighlight = true;
              }
              if (overlay.childElementCount > 0) wrapper.appendChild(overlay);
            } catch {
              // Couche texte indisponible (PDF scanné) : on retombe sur le bandeau.
            }
          }

          const label = document.createElement('span');
          label.className =
            'absolute left-2 top-2 rounded-sm bg-surface-1/90 px-1.5 py-0.5 text-xs font-medium text-text-secondary';
          label.textContent = t.pdfPageLabel(pageNumber);
          wrapper.appendChild(label);

          container.appendChild(wrapper);
          if (pageNumber === citedPage) {
            citedPageRef.current = wrapper;
          }
        }

        if (cancelled) return;
        setHighlightFailed(!anyHighlight);
        setStatus('ready');
        // Défilement vers la page citée une fois montée.
        requestAnimationFrame(() => {
          citedPageRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
        });
      } catch (err) {
        if (cancelled) return;
        setError(errorMessage(err));
        setStatus('error');
      }
    }

    void run();
    return () => {
      cancelled = true;
      for (const url of objectUrls) URL.revokeObjectURL(url);
    };
  }, [citation.document_id, citation.version_no, citation.page, citation.snippet]);

  return (
    <div className="flex h-full flex-col">
      {status === 'loading' && (
        <div className="flex flex-1 items-center justify-center gap-2 text-text-muted">
          <Spinner size="sm" />
          {t.loading}
        </div>
      )}
      {status === 'error' && (
        <div className="flex flex-1 items-center justify-center px-6 text-center text-sm text-danger">
          {error ?? t.loadError}
        </div>
      )}

      {/* Bandeau « passage cité » : toujours visible, et seul repère si le surlignage
          précis a échoué (PDF scanné, extrait reformulé…). */}
      {status === 'ready' && (highlightFailed || citation.snippet) && (
        <div className="shrink-0 border-b border-border bg-warning-soft/60 px-4 py-2.5">
          <p className="text-xs font-medium uppercase tracking-wide text-warning">
            {t.citedPassage}
          </p>
          <p className="mt-0.5 line-clamp-2 text-sm text-text-secondary">{citation.snippet}</p>
          {highlightFailed && (
            <p className="mt-1 text-xs text-text-muted">{t.pdfHighlightFallback}</p>
          )}
        </div>
      )}

      <div
        ref={containerRef}
        className="min-h-0 flex-1 overflow-auto bg-surface-2 p-4"
        aria-hidden={status !== 'ready'}
      />
    </div>
  );
}
