import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { OpsShell } from '@/components/ops/ops-shell';
import { SignInForm } from '@/components/ops/sign-in-form';
import type { CurrentPrincipal } from '@/lib/ops/types';

vi.mock('next/navigation', () => ({
  usePathname: () => '/ops',
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

const BANNED_JARGON =
  /\b(WorkOS|AuthKit|SAML|OIDC|PKCE|PostgreSQL|RLS|ECDSA|SSE|Clock skew|Sync Conflict|Device claimed|Server received)\b/i;

function renderWithQuery(ui: React.ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>{ui}</QueryClientProvider>,
  );
}

describe('Ops Icon-Rail shell, theme toggle & identifier-first Sign-In', () => {
  beforeEach(() => {
    document.documentElement.classList.remove('dark');
    localStorage.clear();
  });

  afterEach(() => {
    document.documentElement.classList.remove('dark');
  });

  it('renders 56px icon-only rail, toggles Daylight/Dark Ops mode, and enforces role navigation visibility', async () => {
    const user = userEvent.setup();
    const payrollPrincipal: CurrentPrincipal = {
      user_id: 'u-1',
      org_id: 'org-1',
      role: 'payroll_admin',
      email: 'payroll@northgatestaffing.com',
      permissions: [
        'org:read',
        'tenant:read',
        'site:read',
        'shift:read',
        'attendance:read',
        'timesheet:read',
        'timesheet:approve',
        'audit:read',
      ],
    };

    const { container } = renderWithQuery(
      <OpsShell principal={payrollPrincipal} streamState="live">
        <div>Board content</div>
      </OpsShell>,
    );

    const rail = screen.getByRole('navigation', {
      name: /Command Center navigation/i,
    });
    expect(rail.className).toContain('w-14');

    // Payroll Admin has Timesheets and Live Timeline, but NOT Exception Reviews
    expect(screen.getByRole('link', { name: /Live Timeline/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Timesheets/i })).toBeInTheDocument();
    expect(
      screen.queryByRole('link', { name: /Exception Reviews/i }),
    ).not.toBeInTheDocument();

    expect(screen.getByText('Payroll Admin')).toBeInTheDocument();
    expect(screen.getByText('Live')).toBeInTheDocument();

    // Daylight -> Dark Ops toggle
    const themeButton = screen.getByRole('button', {
      name: /Switch to Dark Ops mode/i,
    });
    await user.click(themeButton);
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(localStorage.getItem('shiftpulse-theme')).toBe('dark');

    // Toggle back to Daylight
    const daylightButton = screen.getByRole('button', {
      name: /Switch to Daylight mode/i,
    });
    await user.click(daylightButton);
    expect(document.documentElement.classList.contains('dark')).toBe(false);

    expect(container.textContent ?? '').not.toMatch(BANNED_JARGON);
  });

  it('renders identifier-first Sign-In view with plain-language copy and zero jargon', () => {
    const { container } = render(<SignInForm />);

    expect(
      screen.getByRole('heading', { name: /Sign in to ShiftPulse/i }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/Work email/i)).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Continue with Company Sign-In/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Email me a sign-in code/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Client Data Separation/i)).toBeInTheDocument();
    expect(screen.getByText(/Tamper-Proof Check-Ins/i)).toBeInTheDocument();

    expect(container.textContent ?? '').not.toMatch(BANNED_JARGON);
  });
});
