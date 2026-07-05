import { Fragment, useEffect, useState } from 'react';
import type { ComponentType, ReactNode } from 'react';
import type { Components } from 'react-markdown';
import type { CitationOut } from '../../lib/types';
import { CitationBadge } from './CitationBadge';
import { CodeBlock } from './CodeBlock';

/**
 * Rendu markdown riche d'une réponse assistant :
 * - react-markdown + remark-gfm (tableaux, listes de tâches…), remark-math + rehype-katex
 *   pour les formules. KaTeX/Shiki sont lourds → le module react-markdown et ses plugins
 *   sont importés dynamiquement (voir NOTE bundle en bas de fichier).
 * - Les blocs de code passent par <CodeBlock> (Shiki + copier).
 * - Les références `[n]` du texte deviennent des <CitationBadge> cliquables : on
 *   post-traite les nœuds texte pour injecter les badges.
 */

type MarkdownModule = {
  Markdown: ComponentType<{ children: string; components: Components; remarkPlugins: unknown[]; rehypePlugins: unknown[] }>;
  remarkGfm: unknown;
  remarkMath: unknown;
  rehypeKatex: unknown;
};

let modulePromise: Promise<MarkdownModule> | null = null;

async function loadMarkdown(): Promise<MarkdownModule> {
  modulePromise ??= Promise.all([
    import('react-markdown'),
    import('remark-gfm'),
    import('remark-math'),
    import('rehype-katex'),
    // La feuille de style KaTeX est nécessaire au rendu correct des formules.
    import('katex/dist/katex.min.css'),
  ]).then(([md, gfm, math, katex]) => ({
    Markdown: md.default as MarkdownModule['Markdown'],
    remarkGfm: gfm.default,
    remarkMath: math.default,
    rehypeKatex: katex.default,
  }));
  return modulePromise;
}

const CITATION_RE = /\[(\d{1,3})\]/g;

/** Remplace les occurrences `[n]` d'une chaîne par des badges cliquables. */
function injectCitations(
  text: string,
  citations: CitationOut[],
  onOpen: (rank: number) => void,
  activeRank: number | null,
): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  CITATION_RE.lastIndex = 0;
  let key = 0;
  while ((match = CITATION_RE.exec(text)) !== null) {
    const rank = Number(match[1]);
    const citation = citations.find((c) => c.rank === rank);
    if (match.index > lastIndex) {
      nodes.push(<Fragment key={`t-${key}`}>{text.slice(lastIndex, match.index)}</Fragment>);
    }
    if (citation) {
      nodes.push(
        <CitationBadge
          key={`c-${key}`}
          citation={citation}
          active={activeRank === rank}
          onOpen={() => onOpen(rank)}
        />,
      );
    } else {
      // Référence sans passage résolu : on garde le texte brut (ne devrait pas arriver).
      nodes.push(<Fragment key={`r-${key}`}>{match[0]}</Fragment>);
    }
    lastIndex = match.index + match[0].length;
    key += 1;
  }
  if (lastIndex < text.length) {
    nodes.push(<Fragment key={`t-${key}`}>{text.slice(lastIndex)}</Fragment>);
  }
  return nodes;
}

/** Applique injectCitations récursivement aux enfants texte d'un nœud rendu. */
function withCitations(
  children: ReactNode,
  citations: CitationOut[],
  onOpen: (rank: number) => void,
  activeRank: number | null,
): ReactNode {
  if (typeof children === 'string') {
    return injectCitations(children, citations, onOpen, activeRank);
  }
  if (Array.isArray(children)) {
    return children.map((child, i) =>
      typeof child === 'string' ? (
        <Fragment key={i}>{injectCitations(child, citations, onOpen, activeRank)}</Fragment>
      ) : (
        child
      ),
    );
  }
  return children;
}

interface MarkdownMessageProps {
  content: string;
  citations: CitationOut[];
  activeRank: number | null;
  onOpenCitation: (rank: number) => void;
}

export function MarkdownMessage({
  content,
  citations,
  activeRank,
  onOpenCitation,
}: MarkdownMessageProps) {
  const [mod, setMod] = useState<MarkdownModule | null>(null);

  useEffect(() => {
    let active = true;
    void loadMarkdown().then((m) => {
      if (active) setMod(m);
    });
    return () => {
      active = false;
    };
  }, []);

  // Tant que react-markdown n'est pas chargé (premier rendu), on affiche le texte
  // brut avec ses citations — le stream reste lisible immédiatement.
  if (!mod) {
    return (
      <div className="whitespace-pre-wrap break-words text-base text-text-primary">
        {injectCitations(content, citations, onOpenCitation, activeRank)}
      </div>
    );
  }

  const { Markdown, remarkGfm, remarkMath, rehypeKatex } = mod;

  const components: Components = {
    p: ({ children }) => (
      <p className="my-2 leading-relaxed">
        {withCitations(children, citations, onOpenCitation, activeRank)}
      </p>
    ),
    li: ({ children }) => (
      <li className="my-1">{withCitations(children, citations, onOpenCitation, activeRank)}</li>
    ),
    ul: ({ children }) => <ul className="my-2 list-disc pl-5">{children}</ul>,
    ol: ({ children }) => <ol className="my-2 list-decimal pl-5">{children}</ol>,
    h1: ({ children }) => <h1 className="mb-2 mt-4 text-xl font-semibold">{children}</h1>,
    h2: ({ children }) => <h2 className="mb-2 mt-4 text-lg font-semibold">{children}</h2>,
    h3: ({ children }) => <h3 className="mb-1 mt-3 text-base font-semibold">{children}</h3>,
    a: ({ children, href }) => (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="text-accent underline underline-offset-2 hover:no-underline"
      >
        {children}
      </a>
    ),
    strong: ({ children }) => <strong className="font-semibold text-text-primary">{children}</strong>,
    blockquote: ({ children }) => (
      <blockquote className="my-3 border-l-2 border-border-strong pl-3 text-text-secondary">
        {children}
      </blockquote>
    ),
    table: ({ children }) => (
      <div className="my-3 overflow-x-auto rounded-md border border-border">
        <table className="w-full border-collapse text-sm">{children}</table>
      </div>
    ),
    thead: ({ children }) => <thead className="bg-surface-2">{children}</thead>,
    th: ({ children }) => (
      <th className="border-b border-border px-3 py-2 text-left font-medium text-text-secondary">
        {children}
      </th>
    ),
    td: ({ children }) => (
      <td className="border-b border-border px-3 py-2 text-text-primary">
        {withCitations(children, citations, onOpenCitation, activeRank)}
      </td>
    ),
    code: ({ className, children }) => {
      const text = String(children ?? '').replace(/\n$/, '');
      const langMatch = /language-(\w+)/.exec(className ?? '');
      // Code inline (pas de langage, pas de saut de ligne) vs bloc.
      if (!langMatch && !text.includes('\n')) {
        return (
          <code className="rounded-sm bg-surface-2 px-1.5 py-0.5 text-sm text-text-primary">
            {children}
          </code>
        );
      }
      return <CodeBlock code={text} lang={langMatch ? langMatch[1] : null} />;
    },
    pre: ({ children }) => <>{children}</>,
  };

  return (
    <div className="text-base text-text-primary">
      <Markdown
        components={components}
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
      >
        {content}
      </Markdown>
    </div>
  );
}
