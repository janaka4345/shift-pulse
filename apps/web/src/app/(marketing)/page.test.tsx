import { readFileSync } from 'node:fs';
import path from 'node:path';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import HomePage, { dynamic } from '@/app/(marketing)/page';
import {
  SHIFT_STATUS_DEFINITIONS,
  ShiftStatusBadge,
  type ShiftStatusKey,
} from '@/components/marketing/shift-status-badge';

const BANNED_JARGON_PATTERNS = [
  /\bWorkOS\b/i,
  /\bAuthKit\b/i,
  /\bSAML\b/i,
  /\bOIDC\b/i,
  /\bPKCE\b/i,
  /\bPostgreSQL\b/i,
  /\bRLS\b/,
  /\bECDSA\b/i,
  /\bSSE\b/,
  /\bClock skew\b/i,
  /\bSync Conflict\b/i,
  /\bCWV\b/,
  /\bLCP\b/,
  /\bINP\b/,
  /\bCLS\b/,
  /\bTanStack\b/i,
  /\bFastAPI\b/i,
];

describe('Public marketing landing page (/)', () => {
  it('is statically rendered and isolated from WorkOS, TanStack Query, and Command Center code', () => {
    expect(dynamic).toBe('force-static');

    const rootLayoutSource = readFileSync(
      path.resolve(process.cwd(), 'src/app/layout.tsx'),
      'utf8',
    );
    const marketingPageSource = readFileSync(
      path.resolve(process.cwd(), 'src/app/(marketing)/page.tsx'),
      'utf8',
    );

    for (const source of [rootLayoutSource, marketingPageSource]) {
      expect(source).not.toMatch(/workos/i);
      expect(source).not.toMatch(/@tanstack\/react-query/i);
      expect(source).not.toMatch(/\(ops\)/);
    }
  });

  it('renders plain-language operational copy, primary sign-in CTA, explicit-dimension hero image, and JSON-LD', () => {
    const { container } = render(<HomePage />);

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: /Every Shift verified\. Zero blind spots at 07:45 AM\./i,
      }),
    ).toBeInTheDocument();

    const signInLinks = screen.getAllByRole('link', { name: /Sign in/i });
    expect(signInLinks.length).toBeGreaterThanOrEqual(2);
    for (const link of signInLinks) {
      expect(link).toHaveAttribute('href', '/ops');
    }

    const heroImg = screen.getByRole('img', {
      name: /ShiftPulse live shift timeline/i,
    });
    expect(heroImg).toHaveAttribute('width', '1200');
    expect(heroImg).toHaveAttribute('height', '760');

    const jsonLdScript = container.querySelector(
      'script[type="application/ld+json"]',
    );
    expect(jsonLdScript).not.toBeNull();
    const parsed = JSON.parse(jsonLdScript!.textContent ?? '{}');
    expect(parsed['@graph']).toHaveLength(2);

    const visibleText = container.textContent ?? '';
    for (const pattern of BANNED_JARGON_PATTERNS) {
      expect(visibleText).not.toMatch(pattern);
    }
  });

  it('supports interactive live shift timeline horizon switching, shift triage inspection, and offline sync preview', async () => {
    const user = userEvent.setup();
    render(<HomePage />);

    // Horizon switcher updates operational window label
    const horizon24h = screen.getByRole('button', { name: '24h' });
    await user.click(horizon24h);
    expect(horizon24h).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText(/24-hour coverage/i)).toBeInTheDocument();

    // Clicking a shift row updates the docked Exception Triage details
    const conflictRow = screen.getByRole('button', {
      name: /Midtown Retail Flagship/i,
    });
    await user.click(conflictRow);
    expect(screen.getByText(/Recorded on phone/i)).toBeInTheDocument();
    expect(screen.getByText(/Received by system/i)).toBeInTheDocument();

    // Offline check-in preview transitions through Needs Attention -> Uploading -> All Synced
    expect(screen.getByText(/Needs Attention/i)).toBeInTheDocument();
    await user.click(
      screen.getByRole('button', { name: /Simulate Reconnect/i }),
    );
    expect(screen.getByText(/Uploading/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Finish Upload/i }));
    expect(screen.getByText(/All Synced/i)).toBeInTheDocument();
  });

  it('renders all 7 WCAG 2.2 SC 1.4.1 semantic shift status badges with distinct SVG glyphs and plain-language labels', () => {
    const statuses = Object.keys(SHIFT_STATUS_DEFINITIONS) as ShiftStatusKey[];
    expect(statuses).toHaveLength(7);

    const glyphKeys = new Set<string>();
    for (const status of statuses) {
      const { container, unmount } = render(<ShiftStatusBadge status={status} />);
      const svg = container.querySelector('svg');
      expect(svg).not.toBeNull();
      expect(svg).toHaveAttribute('aria-hidden', 'true');
      glyphKeys.add(svg!.innerHTML);

      const label = SHIFT_STATUS_DEFINITIONS[status].label;
      expect(screen.getByText(label)).toBeInTheDocument();
      for (const pattern of BANNED_JARGON_PATTERNS) {
        expect(label).not.toMatch(pattern);
      }
      unmount();
    }

    expect(glyphKeys.size).toBe(7);
  });
});
