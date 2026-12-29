import { Suspense } from 'react';
import type { Metadata } from 'next';

import { SignInForm } from '@/components/ops/sign-in-form';

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: 'Sign in',
  robots: { index: false, follow: false },
};

export default function OpsSignInPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
          Loading sign-in...
        </div>
      }
    >
      <SignInForm />
    </Suspense>
  );
}
