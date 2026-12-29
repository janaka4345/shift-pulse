'use client';

import { useEffect, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  CalendarBlank,
  ClipboardText,
  ListChecks,
  MapPin,
  Moon,
  SignOut,
  Sun,
  WarningDiamond,
} from '@phosphor-icons/react';

import { formatRoleLabel, hasPermission } from '@/lib/ops/mappers';
import type { CurrentPrincipal } from '@/lib/ops/types';
import type { StreamConnectionState } from '@/lib/ops/use-ops-stream';

interface NavItem {
  href: string;
  label: string;
  permission: string;
  icon: typeof CalendarBlank;
  exact?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  {
    href: '/ops',
    label: 'Live Timeline',
    permission: 'shift:read',
    icon: CalendarBlank,
    exact: true,
  },
  {
    href: '/ops/exceptions',
    label: 'Exception Reviews',
    permission: 'exception:read',
    icon: WarningDiamond,
  },
  {
    href: '/ops/roster',
    label: 'Shift Roster',
    permission: 'shift:read',
    icon: ListChecks,
  },
  {
    href: '/ops/sites',
    label: 'Work Sites & Client Tenants',
    permission: 'site:read',
    icon: MapPin,
  },
  {
    href: '/ops/timesheets',
    label: 'Timesheets',
    permission: 'timesheet:read',
    icon: ClipboardText,
  },
];

export function OpsShell({
  principal,
  streamState,
  title,
  subtitle,
  headerActions,
  children,
}: {
  principal: CurrentPrincipal;
  streamState: StreamConnectionState;
  title?: string;
  subtitle?: string;
  headerActions?: ReactNode;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [darkOps, setDarkOps] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem('shiftpulse-theme');
    const isDark =
      saved === 'dark' || document.documentElement.classList.contains('dark');
    if (isDark) {
      document.documentElement.classList.add('dark');
      setDarkOps(true);
    }
  }, []);

  const toggleTheme = () => {
    const next = !darkOps;
    setDarkOps(next);
    if (next) {
      document.documentElement.classList.add('dark');
      localStorage.setItem('shiftpulse-theme', 'dark');
    } else {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('shiftpulse-theme', 'light');
    }
  };

  const handleSignOut = async () => {
    await fetch('/api/ops/auth/sign-out', { method: 'POST' });
    router.replace('/ops/sign-in');
  };

  const visibleNavItems = NAV_ITEMS.filter((item) =>
    hasPermission(principal, item.permission),
  );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Variant B: 56px Icon-Only Left Rail */}
      <nav
        aria-label="Command Center navigation"
        className="sticky top-0 flex h-screen w-14 shrink-0 flex-col items-center justify-between border-r border-sidebar-border bg-sidebar py-3"
      >
        <div className="flex flex-col items-center gap-2">
          <Link
            href="/ops"
            aria-label="ShiftPulse Command Center home"
            title="ShiftPulse"
            className="mb-2 flex h-9 w-9 items-center justify-center rounded-lg bg-[#0B0F11] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M2 8h3l2-4 2 8 2-4h3"
                stroke="#58D3DB"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </Link>

          {visibleNavItems.map((item) => {
            const active = item.exact
              ? pathname === item.href
              : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-label={item.label}
                title={item.label}
                aria-current={active ? 'page' : undefined}
                className={`flex h-10 w-10 items-center justify-center rounded-lg transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${
                  active
                    ? 'bg-primary text-primary-foreground'
                    : 'text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground'
                }`}
              >
                <Icon
                  className="h-5 w-5"
                  weight={active ? 'fill' : 'regular'}
                  aria-hidden="true"
                />
              </Link>
            );
          })}
        </div>

        <div className="flex flex-col items-center gap-2">
          <button
            type="button"
            onClick={toggleTheme}
            aria-pressed={darkOps}
            aria-label={
              darkOps ? 'Switch to Daylight mode' : 'Switch to Dark Ops mode'
            }
            title={darkOps ? 'Daylight mode' : 'Dark Ops mode'}
            className="flex h-10 w-10 items-center justify-center rounded-lg text-sidebar-foreground/75 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            {darkOps ? (
              <Sun className="h-5 w-5" weight="regular" aria-hidden="true" />
            ) : (
              <Moon className="h-5 w-5" weight="regular" aria-hidden="true" />
            )}
          </button>

          <button
            type="button"
            onClick={handleSignOut}
            aria-label="Sign out"
            title="Sign out"
            className="flex h-10 w-10 items-center justify-center rounded-lg text-sidebar-foreground/75 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <SignOut className="h-5 w-5" weight="regular" aria-hidden="true" />
          </button>
        </div>
      </nav>

      {/* Main Content Canvas */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-border bg-surface px-5 py-3">
          <div className="min-w-0">
            {title && (
              <h1 className="truncate text-lg font-semibold tracking-tight text-foreground">
                {title}
              </h1>
            )}
            {subtitle && (
              <p className="truncate text-xs text-muted-foreground">
                {subtitle}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {headerActions}

            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                streamState === 'live'
                  ? 'border-status-checked-in-border bg-status-checked-in-bg text-status-checked-in-fg'
                  : 'border-status-offline-border bg-status-offline-bg text-status-offline-fg'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  streamState === 'live'
                    ? 'bg-status-checked-in-fg'
                    : 'bg-status-offline-fg animate-transient'
                }`}
                aria-hidden="true"
              />
              {streamState === 'live'
                ? 'Live'
                : streamState === 'connecting'
                  ? 'Connecting'
                  : 'Reconnecting'}
            </span>

            <div className="hidden items-center gap-2 border-l border-border pl-3 sm:flex">
              <span className="rounded-md border border-border bg-card px-2 py-0.5 text-xs font-medium text-foreground">
                {formatRoleLabel(principal.role)}
              </span>
              {principal.email && (
                <span className="max-w-[200px] truncate text-xs text-muted-foreground">
                  {principal.email}
                </span>
              )}
            </div>
          </div>
        </header>

        <main className="flex min-w-0 flex-1 flex-col">{children}</main>
      </div>
    </div>
  );
}
