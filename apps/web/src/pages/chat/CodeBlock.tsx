import { useEffect, useRef, useState } from 'react';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';

/**
 * Bloc de code avec coloration Shiki (import dynamique — le moteur et ses grammaires
 * pèsent lourd, on ne les charge qu'à l'affichage d'un premier bloc) et bouton copier.
 *
 * Tant que Shiki n'a pas répondu (ou en cas d'échec), on rend un `<pre>` brut lisible :
 * le contenu reste toujours affiché, la coloration est un progrès non bloquant.
 */

// Cache module-level : un seul highlighter partagé entre tous les blocs.
let highlighterPromise: Promise<{
  codeToHtml: (code: string, opts: { lang: string; themes: { light: string; dark: string } }) => string;
}> | null = null;

async function getHighlighter() {
  highlighterPromise ??= import('shiki').then((shiki) =>
    shiki.createHighlighter({
      themes: ['github-light', 'github-dark'],
      langs: [
        'javascript',
        'typescript',
        'tsx',
        'jsx',
        'python',
        'json',
        'bash',
        'sql',
        'yaml',
        'markdown',
        'html',
        'css',
      ],
    }),
  );
  return highlighterPromise;
}

// Langages chargés par défaut : au-delà, Shiki tombe sur `text` sans erreur.
const KNOWN_LANGS = new Set([
  'javascript',
  'js',
  'typescript',
  'ts',
  'tsx',
  'jsx',
  'python',
  'py',
  'json',
  'bash',
  'sh',
  'shell',
  'sql',
  'yaml',
  'yml',
  'markdown',
  'md',
  'html',
  'css',
]);

export function CodeBlock({ code, lang }: { code: string; lang: string | null }) {
  const [html, setHtml] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const copyTimer = useRef<number | null>(null);

  useEffect(() => {
    let active = true;
    const resolvedLang = lang && KNOWN_LANGS.has(lang) ? lang : 'text';
    getHighlighter()
      .then((hl) => {
        if (!active) return;
        try {
          setHtml(
            hl.codeToHtml(code, {
              lang: resolvedLang,
              themes: { light: 'github-light', dark: 'github-dark' },
            }),
          );
        } catch {
          setHtml(null);
        }
      })
      .catch(() => {
        /* import Shiki échoué : on garde le rendu brut */
      });
    return () => {
      active = false;
    };
  }, [code, lang]);

  useEffect(
    () => () => {
      if (copyTimer.current) window.clearTimeout(copyTimer.current);
    },
    [],
  );

  const handleCopy = () => {
    void navigator.clipboard?.writeText(code).then(() => {
      setCopied(true);
      if (copyTimer.current) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopied(false), 1500);
    });
  };

  return (
    <div className="group relative my-3 overflow-hidden rounded-md border border-border bg-surface-2">
      <button
        type="button"
        onClick={handleCopy}
        className={cn(
          'absolute right-2 top-2 z-10 rounded-sm border border-border bg-surface-1 px-2 py-1 text-xs font-medium text-text-secondary',
          'opacity-0 transition-opacity duration-150 focus-visible:opacity-100 group-hover:opacity-100',
          'hover:text-text-primary',
        )}
      >
        {copied ? strings.chat.codeCopied : strings.chat.copyCode}
      </button>
      {html ? (
        // Sortie Shiki (thème light/dark géré par ses variables CSS) — contenu de confiance
        // car issu du markdown assistant rendu localement, jamais exécuté.
        <div
          className="shiki-block overflow-x-auto p-3 text-sm [&_pre]:!bg-transparent"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      ) : (
        <pre className="overflow-x-auto p-3 text-sm text-text-primary">
          <code>{code}</code>
        </pre>
      )}
    </div>
  );
}
