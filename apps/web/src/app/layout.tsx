import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = {
  title: 'ShiftPulse',
  description: 'Multi-site shift operations and offline-verified attendance.',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: 'system-ui, sans-serif', margin: 0, padding: '2rem', color: '#111827', background: '#f8fafc' }}>
        {children}
      </body>
    </html>
  );
}
