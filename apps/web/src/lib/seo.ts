import type { Metadata } from 'next';

const DEFAULT_SITE_URL = 'https://shiftpulse.orynlabs.site';

export function getSiteUrl(): URL {
  const configured = process.env.NEXT_PUBLIC_SITE_URL?.trim();
  if (configured) {
    try {
      return new URL(configured);
    } catch {
      return new URL(DEFAULT_SITE_URL);
    }
  }
  return new URL(DEFAULT_SITE_URL);
}

export function getSiteOrigin(): string {
  return getSiteUrl().toString().replace(/\/$/, '');
}

export const HERO_MEDIA = {
  src: '/hero-operations.webp',
  width: 1200,
  height: 760,
  alt: 'ShiftPulse live shift timeline showing checked-in workers, offline pending check-ins, and a mobile geofence check-in screen',
} as const;

export const OG_IMAGE = {
  src: '/og-shiftpulse.png',
  width: 1200,
  height: 630,
  alt: 'ShiftPulse — Every Shift verified. Zero blind spots.',
} as const;

const MARKETING_TITLE =
  'ShiftPulse — Multi-Site Shift Operations & Offline Check-In';
const MARKETING_DESCRIPTION =
  'Manage Shifts across every Work Site. Workers check in on iOS or Android even without internet, while Site Managers resolve exceptions and approve Timesheets fast.';

export function buildMarketingMetadata(): Metadata {
  const siteUrl = getSiteUrl();

  return {
    metadataBase: siteUrl,
    title: MARKETING_TITLE,
    description: MARKETING_DESCRIPTION,
    alternates: {
      canonical: '/',
    },
    openGraph: {
      type: 'website',
      url: '/',
      siteName: 'ShiftPulse',
      title: MARKETING_TITLE,
      description: MARKETING_DESCRIPTION,
      images: [
        {
          url: OG_IMAGE.src,
          width: OG_IMAGE.width,
          height: OG_IMAGE.height,
          alt: OG_IMAGE.alt,
        },
      ],
    },
    twitter: {
      card: 'summary_large_image',
      title: MARKETING_TITLE,
      description: MARKETING_DESCRIPTION,
      images: [OG_IMAGE.src],
    },
  };
}

export function buildStructuredData() {
  const siteUrl = getSiteOrigin();

  return {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'Organization',
        name: 'ShiftPulse',
        url: siteUrl,
        logo: `${siteUrl}${OG_IMAGE.src}`,
        description:
          'Multi-site workforce operations platform for managing Shifts, offline mobile check-ins, Exception Reviews, and Timesheets across Work Sites.',
      },
      {
        '@type': 'SoftwareApplication',
        name: 'ShiftPulse',
        applicationCategory: 'BusinessApplication',
        operatingSystem: 'Web, iOS, Android',
        url: siteUrl,
        description: MARKETING_DESCRIPTION,
        featureList: [
          'Live multi-site Shift timeline',
          'Offline-first mobile check-in on iOS and Android',
          'Circular Work Site Geofence verification',
          'Dual-timestamp Exception Review and Timesheet approval',
          'Strict Client Data Separation across Client Tenants',
        ],
      },
    ],
  };
}
