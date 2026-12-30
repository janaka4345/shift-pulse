import Image from 'next/image';
import {
  CheckCircle,
  ClipboardText,
  ShieldCheck,
} from '@phosphor-icons/react/dist/ssr';

import { LiveTimelinePreview } from '@/components/marketing/live-timeline-preview';
import { OfflineCheckInPreview } from '@/components/marketing/offline-checkin-preview';
import { Button } from '@/components/ui/button';
import {
  HERO_MEDIA,
  buildMarketingMetadata,
  buildStructuredData,
} from '@/lib/seo';

export const dynamic = 'force-static';
export const metadata = buildMarketingMetadata();

const NAV_LINKS = [
  { href: '#live-operations', label: 'Live Operations' },
  { href: '#field-mobile', label: 'Field Mobile' },
  { href: '#security', label: 'Security' },
] as const;

const OPERATIONAL_GUARANTEES = [
  {
    icon: ShieldCheck,
    title: 'Client Data Separation',
    description:
      'Every Client Tenant and Work Site stays strictly separated. Site Managers see only the Work Sites they oversee, while Organization Admins keep full visibility.',
  },
  {
    icon: CheckCircle,
    title: 'Tamper-Proof Check-Ins',
    description:
      'Each Worker check-in captures Work Site distance, device confirmation, and dual timestamps so Exception Reviews are settled with clear evidence.',
  },
  {
    icon: ClipboardText,
    title: 'Audit-Ready Timesheets',
    description:
      'Payable hours are calculated automatically from verified Shifts and Exception Reviews, giving Payroll Admins clean records ready for pay-period close.',
  },
] as const;

export default function HomePage() {
  const structuredData = buildStructuredData();

  return (
    <div className="min-h-screen bg-background text-foreground">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }}
      />

      {/* Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
          <a
            href="/"
            className="flex items-center gap-2.5 text-foreground focus-visible:rounded-md"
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
          </a>

          <nav
            aria-label="Primary navigation"
            className="hidden items-center gap-7 text-sm text-muted-foreground md:flex"
          >
            {NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="transition-colors hover:text-foreground"
              >
                {link.label}
              </a>
            ))}
          </nav>

          <Button asChild size="sm">
            <a href="/ops">Sign in</a>
          </Button>
        </div>
      </header>

      <main>
        {/* Hero Section */}
        <section className="border-b border-border bg-surface">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:items-center lg:gap-12 lg:px-8 lg:py-20">
            <div className="space-y-6 lg:col-span-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-xs font-medium text-foreground">
                <span
                  className="h-2 w-2 rounded-full bg-primary-text"
                  aria-hidden="true"
                />
                <span>Works even without internet</span>
              </div>

              <h1 className="text-4xl font-semibold leading-[1.08] tracking-tight text-foreground sm:text-5xl">
                Every Shift verified. Zero blind spots at 07:45 AM.
              </h1>

              <p className="max-w-xl text-base leading-relaxed text-muted-foreground sm:text-lg">
                Track Shifts across every Work Site. Workers check in on iOS or
                Android even offline, while Site Managers clear exceptions and
                approve Timesheets fast.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Button asChild size="lg">
                  <a href="/ops">Sign in to Command Center</a>
                </Button>
                <Button asChild variant="outline" size="lg">
                  <a href="#field-mobile">See Offline Check-In</a>
                </Button>
              </div>

              <p className="pt-2 text-xs text-muted-foreground">
                Instant web dashboard · Offline iOS &amp; Android check-in ·
                Audit-ready Timesheets
              </p>
            </div>

            <div className="lg:col-span-6">
              <div className="overflow-hidden rounded-xl border border-border bg-card p-2">
                <Image
                  src={HERO_MEDIA.src}
                  width={HERO_MEDIA.width}
                  height={HERO_MEDIA.height}
                  alt={HERO_MEDIA.alt}
                  priority
                  fetchPriority="high"
                  sizes="(max-width: 1024px) 100vw, 560px"
                  className="h-auto w-full rounded-lg border border-border"
                />
              </div>
            </div>
          </div>
        </section>

        {/* Interactive Operational Previews */}
        <div className="mx-auto max-w-6xl space-y-20 px-4 py-16 sm:px-6 lg:px-8 lg:py-20 [content-visibility:auto] [contain-intrinsic-size:1px_1200px]">
          <LiveTimelinePreview />
          <OfflineCheckInPreview />
        </div>

        {/* Operational Guarantees — Unified Hairline Strip */}
        <section
          id="security"
          aria-labelledby="security-heading"
          className="scroll-mt-24 border-y border-border bg-surface [content-visibility:auto] [contain-intrinsic-size:1px_420px]"
        >
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:px-8 lg:py-20">
            <div className="max-w-2xl">
              <h2
                id="security-heading"
                className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl"
              >
                Built for multi-client staffing and clean payroll close
              </h2>
              <p className="mt-2 text-base leading-relaxed text-muted-foreground">
                Every Client Tenant, Work Site, and Timesheet follows clear
                operational boundaries from shift creation to payroll approval.
              </p>
            </div>

            <div className="mt-10 grid divide-y divide-border rounded-xl border border-border bg-background md:grid-cols-3 md:divide-x md:divide-y-0">
              {OPERATIONAL_GUARANTEES.map(({ icon: Icon, title, description }) => (
                <div key={title} className="p-6">
                  <Icon
                    className="h-5 w-5 text-primary-text"
                    weight="fill"
                    aria-hidden="true"
                  />
                  <h3 className="mt-3 text-base font-semibold text-foreground">
                    {title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                    {description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Closing Sign-In Band */}
        <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:px-8 lg:py-20">
          <div className="flex flex-col justify-between gap-6 rounded-xl border border-border bg-surface p-8 sm:flex-row sm:items-center sm:p-10">
            <div className="max-w-xl">
              <h2 className="text-2xl font-semibold tracking-tight text-foreground">
                Ready to run calmer multi-site shifts?
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground sm:text-base">
                Sign in with your work email to open your Organization&apos;s
                Live Operations Board, Work Sites, and Timesheets.
              </p>
            </div>
            <div className="shrink-0">
              <Button asChild size="lg">
                <a href="/ops">Sign in</a>
              </Button>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-border bg-surface">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-4 px-4 py-8 text-xs text-muted-foreground sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <div className="font-medium text-foreground">ShiftPulse</div>
          <div className="flex flex-wrap items-center gap-6">
            {NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="hover:text-foreground"
              >
                {link.label}
              </a>
            ))}
            <a href="/ops" className="hover:text-foreground">
              Sign in
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
