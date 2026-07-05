import { Monogram } from '../../components/Monogram';
import { strings } from '../../lib/strings';

const t = strings.chat;

/**
 * Écran d'accueil d'une conversation vide : présentation + 3 exemples de questions
 * cliquables sur le corpus (états vides soignés, US1).
 */
export function WelcomeScreen({ onExample }: { onExample: (question: string) => void }) {
  return (
    <div className="flex min-h-0 flex-1 items-center justify-center overflow-y-auto p-6">
      <div className="flex w-full max-w-lg flex-col items-center text-center">
        <Monogram size={44} />
        <h1 className="mt-4 text-2xl font-semibold tracking-tight text-text-primary">
          {t.welcomeTitle}
        </h1>
        <p className="mt-2 max-w-md text-base text-text-secondary">{t.welcomeDescription}</p>

        <p className="mb-2 mt-8 text-xs font-medium uppercase tracking-wide text-text-muted">
          {t.examplesLabel}
        </p>
        <div className="flex w-full flex-col gap-2">
          {t.examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => onExample(example)}
              className="rounded-md border border-border bg-surface-1 px-4 py-3 text-left text-base text-text-secondary transition-colors duration-150 hover:border-accent hover:text-text-primary"
            >
              {example}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
