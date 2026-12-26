import React, { useState } from 'react';
import { UserPlus } from 'lucide-react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { AppShell } from '../components/layout/AppShell';
import { Badge, Button, Card, DataStateBanner, FormField } from '../components/ui';
import { useAuth } from '../context/AuthContext';

export const RegisterPage: React.FC = () => {
  const { isAuthenticated, register, error, clearError } = useAuth();
  const navigate = useNavigate();

  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [acceptConsent, setAcceptConsent] = useState(true);
  const [localError, setLocalError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    setLocalError(null);

    if (displayName.trim().length < 2) {
      setLocalError('Display name must be at least 2 characters.');
      return;
    }
    if (password.length < 10 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      setLocalError('Password must be at least 10 characters and include at least one letter and one digit.');
      return;
    }
    if (!acceptConsent) {
      setLocalError('Please accept the data and workspace privacy notice to continue.');
      return;
    }

    setSubmitting(true);
    try {
      const created = await register(email.trim(), password, displayName.trim(), acceptConsent);
      navigate('/login', { replace: true, state: { registeredEmail: created.email } });
    } catch {
      // Surfacing via AuthContext error
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      title="Create AgroPulse Account"
      subtitle="Self-registration provisions a standard FARMER account"
      breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'Register' }]}
      hideRuntimeBar
    >
      <div className="max-w-md mx-auto space-y-4">
        <DataStateBanner
          tone="info"
          title="Default Role: FARMER"
          detail="Public registration strictly creates a FARMER account with least-privilege permissions. Privileged roles (TRADER, FPO, AGRICULTURAL_BUSINESS, RESEARCHER, AGRICULTURAL_ADVISOR, PLATFORM_ADMIN) require explicit administrator assignment."
        />

        {(localError || error) ? (
          <DataStateBanner tone="error" title="Registration failed" detail={localError ?? error ?? undefined} />
        ) : null}

        <Card
          title="Farmer Registration"
          subtitle="Passwords are hashed cleanly using memory-hard KDF (never logged or stored plain)"
          badge={<Badge tone="verified">Least Privilege</Badge>}
        >
          <form onSubmit={handleSubmit} className="space-y-4">
            <FormField
              id="auth-reg-name"
              name="display_name"
              label="Full Name / Farm Name"
              inputProps={{
                type: 'text',
                required: true,
                value: displayName,
                onChange: (e) => setDisplayName(e.target.value),
                placeholder: 'Ramesh Kumar',
              }}
            />

            <FormField
              id="auth-reg-email"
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
              id="auth-reg-password"
              name="password"
              label="Password"
              hint="Minimum 10 characters with at least one letter and one digit."
              inputProps={{
                type: 'password',
                autoComplete: 'new-password',
                required: true,
                value: password,
                onChange: (e) => setPassword(e.target.value),
              }}
            />

            <label
              htmlFor="auth-reg-consent"
              className="flex items-start gap-2.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 text-xs text-[var(--ap-text-secondary)] cursor-pointer"
            >
              <input
                id="auth-reg-consent"
                name="accept_consent"
                type="checkbox"
                checked={acceptConsent}
                onChange={(e) => setAcceptConsent(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-[var(--ap-accent-teal)]"
              />
              <span>
                I consent to storing my account identity and workspace preferences in AgroPulse-AI (minimum required profile data only).
              </span>
            </label>

            <Button
              type="submit"
              variant="primary"
              fullWidth
              disabled={submitting}
              iconLeft={<UserPlus size={15} />}
            >
              {submitting ? 'Creating Account...' : 'Create Farmer Account'}
            </Button>
          </form>

          <div className="mt-4 pt-3 border-t border-[var(--ap-border-subtle)] flex items-center justify-between text-xs">
            <span className="text-[var(--ap-text-secondary)]">Already registered?</span>
            <Link to="/login" className="font-bold text-[var(--ap-accent-teal)] hover:underline">
              Sign In
            </Link>
          </div>
        </Card>
      </div>
    </AppShell>
  );
};

export default RegisterPage;
