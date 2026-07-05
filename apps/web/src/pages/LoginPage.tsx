import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Monogram } from '../components/Monogram';
import { Button } from '../components/ui/Button';
import { Field } from '../components/ui/Field';
import { Input } from '../components/ui/Input';
import { errorMessage } from '../lib/errors';
import { strings } from '../lib/strings';
import { useAuthStore } from '../stores/auth';

/** Page de connexion : carte centrée, formulaire accessible, erreur générique. */
export function LoginPage() {
  const login = useAuthStore((state) => state.login);
  const status = useAuthStore((state) => state.status);
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? '/collections';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Déjà connecté (ou connexion réussie) → retour vers la page demandée.
  useEffect(() => {
    if (status === 'authenticated') {
      navigate(from, { replace: true });
    }
  }, [status, from, navigate]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return; // garde anti double-submit
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-bg flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="rounded-lg border border-border bg-surface-1 p-8 shadow-md">
          <div className="mb-8 flex flex-col items-center gap-3 text-center">
            <Monogram size={40} />
            <h1 className="text-2xl font-semibold tracking-tight text-text-primary">
              {strings.app.name}
            </h1>
            <p className="text-base text-text-secondary">{strings.auth.subtitle}</p>
          </div>

          <form onSubmit={(event) => void handleSubmit(event)} noValidate className="flex flex-col gap-4">
            <Field label={strings.auth.email}>
              <Input
                type="email"
                name="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </Field>
            <Field label={strings.auth.password}>
              <Input
                type="password"
                name="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </Field>

            {error && (
              <p role="alert" className="rounded-sm bg-danger-soft px-3 py-2 text-sm text-danger">
                {error}
              </p>
            )}

            <Button type="submit" loading={submitting} className="mt-2 w-full">
              {strings.auth.submit}
            </Button>
          </form>
        </div>

        <p className="mt-6 text-center text-sm text-text-muted">{strings.app.tagline}</p>
      </div>
    </div>
  );
}
