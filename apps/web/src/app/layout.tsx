import type { Metadata } from 'next';
import localFont from 'next/font/local';
import type { ReactNode } from 'react';

import { getSiteUrl } from '@/lib/seo';
import './globals.css';

const ibmPlexSans = localFont({
  src: [
    { path: './fonts/ibm_plex_sans_regular.ttf', weight: '400', style: 'normal' },
    { path: './fonts/ibm_plex_sans_medium.ttf', weight: '500', style: 'normal' },
    { path: './fonts/ibm_plex_sans_semibold.ttf', weight: '600', style: 'normal' },
    { path: './fonts/ibm_plex_sans_bold.ttf', weight: '700', style: 'normal' },
  ],
  variable: '--font-ibm-plex-sans',
  display: 'swap',
  preload: false,
});

const ibmPlexMono = localFont({
  src: [
    { path: './fonts/ibm_plex_mono_regular.ttf', weight: '400', style: 'normal' },
    { path: './fonts/ibm_plex_mono_medium.ttf', weight: '500', style: 'normal' },
    { path: './fonts/ibm_plex_mono_semibold.ttf', weight: '600', style: 'normal' },
  ],
  variable: '--font-ibm-plex-mono',
  display: 'swap',
  preload: false,
});

export const metadata: Metadata = {
  metadataBase: getSiteUrl(),
  title: {
    default: 'ShiftPulse',
    template: '%s | ShiftPulse',
  },
  description: 'Multi-site Shift operations and offline-verified attendance.',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      className={`${ibmPlexSans.variable} ${ibmPlexMono.variable}`}
    >
      <body className="min-h-screen bg-background text-foreground font-sans antialiased">
        {children}
      </body>
    </html>
  );
}
