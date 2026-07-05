import { Link } from 'react-router-dom';
import { CheckIcon, LibraryIcon } from '../../components/icons';
import { Monogram } from '../../components/Monogram';
import { Button } from '../../components/ui/Button';
import { Spinner } from '../../components/ui/Spinner';
import { cn } from '../../lib/cn';
import { strings } from '../../lib/strings';

const t = strings.onboarding;

/** Lien stylé comme un bouton fantôme (mêmes tailles/états que <Button variant="ghost" size="sm">). */
const ghostLinkClass =
  'inline-flex h-8 select-none items-center justify-center gap-1.5 whitespace-nowrap rounded-sm px-3 text-sm font-medium text-text-primary transition-colors duration-150 ease-smooth hover:bg-surface-2';

/** État visuel d'une étape : cochée, en cours, ou en attente. */
type StepState = 'done' | 'current' | 'pending';

const stepStateLabel: Record<StepState, string> = {
  done: t.stateDone,
  current: t.stateCurrent,
  pending: t.statePending,
};

/** Pastille numérotée / cochée en tête d'une étape. */
function StepMarker({ index, state }: { index: number; state: StepState }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold',
        state === 'done'
          ? 'bg-success-soft text-success'
          : state === 'current'
            ? 'bg-accent text-on-accent'
            : 'bg-surface-2 text-text-muted',
      )}
    >
      {state === 'done' ? <CheckIcon size={15} /> : index}
    </span>
  );
}

function Step({
  index,
  state,
  title,
  children,
}: {
  index: number;
  state: StepState;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <li className="flex gap-3.5">
      <StepMarker index={index} state={state} />
      <div className="min-w-0 flex-1 pb-1">
        <div className="flex items-center gap-2">
          <h2
            className={cn(
              'text-base font-semibold',
              state === 'pending' ? 'text-text-muted' : 'text-text-primary',
            )}
          >
            {title}
          </h2>
          <span className="sr-only">— {stepStateLabel[state]}</span>
        </div>
        <div className="mt-1.5 text-base text-text-secondary">{children}</div>
      </div>
    </li>
  );
}

export interface OnboardingScreenProps {
  /** L'utilisateur courant est administrateur (peut charger le jeu de démo). */
  isAdmin: boolean;
  /** Nombre de documents ingérés (0 tant que le corpus est vide). */
  documentCount: number;
  /** Nombre de jobs d'ingestion actifs (attente + en cours). */
  activeJobs: number;
  /** Chargement du jeu de démo en cours (POST /demo/seed). */
  seeding: boolean;
  onSeedDemo: () => void;
  /** Pré-remplit une question de démo dans le composer. */
  onAskDemo: () => void;
  onDismiss: () => void;
}

/**
 * Onboarding « corpus vide » (006-admin-packaging) : parcours 3 étapes qui remplace le
 * WelcomeScreen tant que la base est vide. Jamais bloquant (lien « passer »), avec des
 * états visuels qui se cochent au fil de l'ingestion.
 */
export function OnboardingScreen({
  isAdmin,
  documentCount,
  activeJobs,
  seeding,
  onSeedDemo,
  onAskDemo,
  onDismiss,
}: OnboardingScreenProps) {
  const hasDocuments = documentCount > 0;
  const ingesting = activeJobs > 0;

  // ① cochée dès qu'un document existe OU qu'une ingestion démarre.
  const step1State: StepState = hasDocuments || ingesting ? 'done' : 'current';
  // ② cochée quand plus aucune ingestion active ET qu'il y a des documents ; en cours
  //    pendant l'ingestion ; en attente sinon.
  const step2State: StepState = hasDocuments && !ingesting ? 'done' : ingesting ? 'current' : 'pending';
  // ③ disponible (en cours) dès qu'un document est prêt ; en attente avant.
  const step3State: StepState = hasDocuments ? 'current' : 'pending';

  return (
    <div className="flex min-h-0 flex-1 items-center justify-center overflow-y-auto p-6">
      <section
        aria-labelledby="onboarding-title"
        className="w-full max-w-lg rounded-lg border border-border bg-surface-1 p-6 shadow-sm"
      >
        <div className="flex flex-col items-center text-center">
          <Monogram size={40} />
          <h1
            id="onboarding-title"
            className="mt-3 text-xl font-semibold tracking-tight text-text-primary"
          >
            {t.title}
          </h1>
          <p className="mt-1.5 max-w-md text-base text-text-secondary">{t.description}</p>
        </div>

        <ol aria-label={t.stepsLabel} className="mt-6 flex flex-col gap-5">
          <Step index={1} state={step1State} title={t.step1Title}>
            <p>{isAdmin ? t.step1DescriptionAdmin : t.step1DescriptionMember}</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {isAdmin ? (
                <>
                  <Button size="sm" onClick={onSeedDemo} loading={seeding} disabled={seeding}>
                    {t.seedDemo}
                  </Button>
                  <Link to="/library" className={ghostLinkClass}>
                    <LibraryIcon size={14} />
                    {t.openLibrary}
                  </Link>
                </>
              ) : (
                <>
                  <span className="text-sm text-text-muted">{t.askAdmin}</span>
                  <Link to="/library" className={ghostLinkClass}>
                    <LibraryIcon size={14} />
                    {t.openLibrary}
                  </Link>
                </>
              )}
            </div>
          </Step>

          <Step index={2} state={step2State} title={t.step2Title}>
            <p>{t.step2Description}</p>
            <p className="mt-1.5 flex items-center gap-2 text-sm font-medium">
              {ingesting ? (
                <>
                  <Spinner size="sm" />
                  <span className="text-accent">{t.step2Active(activeJobs)}</span>
                </>
              ) : hasDocuments ? (
                <span className="text-success">{t.step2Done}</span>
              ) : (
                <span className="text-text-muted">{t.step2Idle}</span>
              )}
            </p>
          </Step>

          <Step index={3} state={step3State} title={t.step3Title}>
            <p>{t.step3Description}</p>
            <div className="mt-3">
              {hasDocuments ? (
                <Button size="sm" onClick={onAskDemo}>
                  {t.step3Cta}
                </Button>
              ) : (
                <span className="text-sm text-text-muted">{t.step3Waiting}</span>
              )}
            </div>
          </Step>
        </ol>

        <div className="mt-6 flex justify-center border-t border-border pt-4">
          <button
            type="button"
            onClick={onDismiss}
            className="text-sm text-text-muted underline-offset-2 transition-colors duration-150 hover:text-text-secondary hover:underline"
          >
            {t.skip}
          </button>
        </div>
      </section>
    </div>
  );
}
