import React, { useState } from 'react';
import { KeyRound, LogIn } from 'lucide-react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AppShell } from '../components/layout/AppShell';
import { Badge, Button, Card, DataStateBanner, FormField } from '../components/ui';
import { useAuth } from '../context/AuthContext';

export const LoginPage: React.FC = () => {
  const { isAuthenticated, login, error, clearError } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = (location.state as { from?: string; sessionExpired?: boolean; registeredEmail?: string } | null) ?? null;

  const [email, setEmail] = useState(state?.registeredEmail ?? '');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [resetDisclosed, setResetDisclosed] = useState(false);

  const redirectTo = state?.from && state.from !== '/login' ? state.from : '/dashboard';

  if (isAuthenticated) {
    return <Navigate to={redirectTo} replace />;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    setLocalError(null);
    if (!email.trim() || !password) {
      setLocalError('Please enter both email address and password.');
      return;
    }
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(redirectTo, { replace: true });
    } catch {
      // Error surfaced cleanly via AuthContext
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      title="Sign In to AgroPulse"
      subtitle="Authenticate with your registered AgroPulse account"
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Sign In' }]}
      hideRuntimeBar
    >
      <div className="max-w-md mx-auto space-y-4">
        {state?.sessionExpired ? (
          <DataStateBanner
            tone="warning"
            title="Session expired"
            detail="Your previous session ended or rotated. Sign in again to restore access."
          />
        ) : null}

        {state?.registeredEmail ? (
          <DataStateBanner
            tone="success"
            title="Farmer account created"
            detail="Registration succeeded with the default FARMER role. Sign in with your new credentials."
          />
        ) : null}

        {(localError || error) ? (
          <DataStateBanner tone="error" title="Sign-in failed" detail={localError ?? error ?? undefined} />
        ) : null}

        <Card
          title="Account Sign In"
          subtitle="Short-lived memory access token + HttpOnly rotated refresh cookie"
          badge={<Badge tone="verified">7-Role RBAC</Badge>}
        >
          <form onSubmit={handleSubmit} className="space-y-4">
            <FormField
              id="auth-login-email"
              name="email"
              label="Email Address"
              inputProps={{
                type: 'email',
                autoComplete: 'email',
                required: true,
                value: email,
                onChange: (e) => setEmail(e.target.value),
                placeholder: 'farmer@example.com',
              }}
            />

            <FormField
              id="auth-login-password"
              name="password"
              label="Password"
              inputProps={{
                type: 'password',
                autoComplete: 'current-password',
                required: true,
                value: password,
                onChange: (e) => setPassword(e.target.value),
                placeholder: 'Enter your password',
              }}
            />

            <Button
              type="submit"
              variant="primary"
              fullWidth
              disabled={submitting}
              iconLeft={<LogIn size={15} />}
            >
              {submitting ? 'Signing In...' : 'Sign In'}
            </Button>
          </form>

          <div className="mt-4 pt-3 border-t border-[var(--ap-border-subtle)] space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[var(--ap-text-secondary)]">Need a farmer account?</span>
              <Link to="/register" className="font-bold text-[var(--ap-accent-teal)] hover:underline">
                Register Account
              </Link>
            </div>
            <button
              type="button"
              onClick={() => setResetDisclosed((prev) => !prev)}
              className="min-h-[36px] inline-flex items-center gap-1.5 text-[11px] font-semibold text-[var(--ap-text-muted)] hover:text-[var(--ap-text-primary)] cursor-pointer"
            >
              <KeyRound size={13} />
              <span>Forgot password?</span>
            </button>
            {resetDisclosed ? (
              <DataStateBanner
                tone="info"
                title="Password Reset Not Configured"
                detail="Automated email password recovery is NOT CONFIGURED in this deployment because no verified SMTP delivery provider is enabled. Contact a Platform Administrator for supervised account recovery."
              />
            ) : null}
          </div>
        </Card>
      </div>
    </AppShell>
  );
};

export default LoginPage;
