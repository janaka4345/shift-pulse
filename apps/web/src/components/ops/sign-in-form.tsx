'use client';

import { useState, type FormEvent } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { ShieldCheck } from '@phosphor-icons/react';

import { Button } from '@/components/ui/button';

export function SignInForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = searchParams.get('next') || '/ops';
  const errorParam = searchParams.get('error');

  const [email, setEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(
    errorParam === 'session_expired'
      ? 'Your sign-in session expired. Enter your work email to try again.'
      : errorParam === 'sign_in_failed'
        ? 'We could not complete your company sign-in. Please try again.'
        : null,
  );
  const [showLocalSession, setShowLocalSession] = useState(false);
  const [localToken, setLocalToken] = useState('');

  const startSignIn = async (method: 'sso' | 'magic') => {
    setErrorMessage(null);
    if (!email.trim() || !email.includes('@')) {
      setErrorMessage('Enter a valid work email address to continue.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await fetch('/api/ops/auth/authorize', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ email: email.trim(), method, next: nextPath }),
      });

      const data = (await res.json()) as {
        mode?: string;
        authorize_url?: string;
        detail?: string;
        message?: string;
      };

      if (!res.ok) {
        setErrorMessage(
          data.detail || 'Unable to start sign-in. Please try again.',
        );
        return;
      }

      if (data.mode === 'redirect' && data.authorize_url) {
        window.location.assign(data.authorize_url);
        return;
      }

      if (data.mode === 'local_session') {
        setShowLocalSession(true);
        setErrorMessage(data.message ?? null);
      }
    } catch {
      setErrorMessage('Unable to reach the sign-in service. Check your connection.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void startSignIn('sso');
  };

  const handleLocalSessionSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    setSubmitting(true);
    try {
      const res = await fetch('/api/ops/auth/session', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ bearer_token: localToken.trim() }),
      });
      const data = (await res.json()) as { detail?: string };
      if (!res.ok) {
        setErrorMessage(data.detail || 'Access token was rejected.');
        return;
      }
      router.replace(nextPath.startsWith('/ops') ? nextPath : '/ops');
    } catch {
      setErrorMessage('Unable to start local session.');
    } finally {
      setSubmitting(false);
    }
  };

  const recognizedDomain = email.includes('@') && email.split('@')[1]?.includes('.');

  return (
    <div className="grid min-h-screen bg-background lg:grid-cols-12">
      {/* Left: Identifier-first Sign-In Card */}
      <div className="flex flex-col justify-between p-6 sm:p-10 lg:col-span-6">
        <Link
          href="/"
          className="inline-flex items-center gap-2.5 self-start text-foreground focus-visible:rounded-md"
        >
          <span
            className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#0B0F11]"
            aria-hidden="true"
          >
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
              <path
                d="M2 8h3l2-4 2 8 2-4h3"
                stroke="#58D3DB"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span className="text-base font-semibold tracking-tight">
            ShiftPulse
          </span>
        </Link>

        <div className="mx-auto my-12 w-full max-w-md rounded-xl border border-border bg-surface p-8">
          <div className="space-y-2">
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">
              Sign in to ShiftPulse
            </h1>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Enter your work email and we&apos;ll take you straight to your
              company sign-in.
            </p>
          </div>

          {errorMessage && (
            <div
              role="alert"
              className="mt-4 rounded-lg border border-status-conflict-border bg-status-conflict-bg px-3.5 py-2.5 text-xs font-medium text-status-conflict-fg"
            >
              {errorMessage}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="work-email"
                className="block text-xs font-medium text-foreground"
              >
                Work email
              </label>
              <input
                id="work-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="ops.lead@northgatestaffing.com"
                className="w-full rounded-lg border border-border-strong bg-input px-3 py-2.5 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring"
              />
              {recognizedDomain && (
                <p className="text-xs text-primary-text">
                  Organization recognized · Ready to sign in
                </p>
              )}
            </div>

            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting
                ? 'Routing to company sign-in...'
                : 'Continue with Company Sign-In'}
            </Button>

            <Button
              type="button"
              variant="ghost"
              className="w-full"
              disabled={submitting}
              onClick={() => void startSignIn('magic')}
            >
              Email me a sign-in code
            </Button>
          </form>

          {showLocalSession && (
            <form
              onSubmit={handleLocalSessionSubmit}
              className="mt-6 space-y-3 border-t border-border pt-5"
            >
              <label
                htmlFor="local-access-token"
                className="block text-xs font-medium text-foreground"
              >
                Local session token
              </label>
              <input
                id="local-access-token"
                type="password"
                value={localToken}
                onChange={(e) => setLocalToken(e.target.value)}
                placeholder="Paste local sign-in token"
                className="w-full rounded-lg border border-border-strong bg-input px-3 py-2 text-xs text-foreground tabular-data"
              />
              <Button
                type="submit"
                variant="outline"
                size="sm"
                className="w-full"
                disabled={submitting || !localToken.trim()}
              >
                Start local session
              </Button>
            </form>
          )}
        </div>

        <p className="text-xs text-muted-foreground">
          Need mobile check-in? Open the ShiftPulse iOS or Android app.
        </p>
      </div>

      {/* Right: Calm Dark Control-Room Security Panel */}
      <aside className="hidden flex-col justify-between bg-[#0B0E0F] p-12 text-[#EAEDEF] lg:col-span-6 lg:flex">
        <div className="space-y-3">
          <div className="inline-flex items-center gap-2 text-xs font-medium text-[#58D3DB]">
            <ShieldCheck className="h-4 w-4" weight="fill" aria-hidden="true" />
            <span>Organization Security</span>
          </div>
          <h2 className="max-w-md text-3xl font-semibold leading-tight tracking-tight">
            Strict privacy between every Client Tenant and Work Site.
          </h2>
          <p className="max-w-md text-sm leading-relaxed text-[#9BA6AD]">
            Site Managers see only their assigned Work Sites, while Ops
            Dispatchers and Payroll Admins monitor live Shifts and approve
            Timesheets in one Command Center.
          </p>
        </div>

        <div className="space-y-3 rounded-xl border border-[#2C353C] bg-[#121518] p-6 text-sm">
          <div className="flex items-center justify-between">
            <span className="font-semibold">Organization Protection</span>
            <span className="text-xs text-[#89DFA8] tabular-data">Active</span>
          </div>
          <div className="flex items-center justify-between border-t border-[#232A30] pt-3">
            <span className="text-[#9BA6AD]">Client Data Separation</span>
            <span className="text-xs text-[#58D3DB] tabular-data">
              Protected
            </span>
          </div>
          <div className="flex items-center justify-between border-t border-[#232A30] pt-3">
            <span className="text-[#9BA6AD]">Tamper-Proof Check-Ins</span>
            <span className="text-xs text-[#89DFA8] tabular-data">
              Verified
            </span>
          </div>
        </div>

        <div className="text-xs text-[#9BA6AD]">
          Company Sign-In · Encrypted Offline Sync · Audit-Ready Timesheets
        </div>
      </aside>
    </div>
  );
}
