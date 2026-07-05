import { PageHeader } from '../components/PageHeader';
import { EmptyState } from '../components/ui/EmptyState';
import { strings } from '../lib/strings';

/** Page d'attente pour les sections livrées en 002+. */
export function PlaceholderPage({ title }: { title: string }) {
  return (
    <>
      <PageHeader title={title} />
      <EmptyState title={strings.placeholder.title} description={strings.placeholder.description} />
    </>
  );
}
