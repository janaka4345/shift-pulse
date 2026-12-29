import type { Metadata } from 'next';
import type { ReactNode } from 'react';

import { OpsProviders } from '@/components/ops/ops-providers';

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: 'Command Center',
  robots: { index: false, follow: false },
};

export default function OpsRootLayout({ children }: { children: ReactNode }) {
  return <OpsProviders>{children}</OpsProviders>;
}
