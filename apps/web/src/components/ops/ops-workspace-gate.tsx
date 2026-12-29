'use client';

import { useEffect, type ReactNode } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';

import { OpsShell } from '@/components/ops/ops-shell';
import { Button } from '@/components/ui/button';
import { fetchMe, opsQueryKeys } from '@/lib/ops/api-client';
import { OpsApiError, type CurrentPrincipal } from '@/lib/ops/types';
import { useOpsStream } from '@/lib/ops/use-ops-stream';

export function OpsWorkspaceGate({
  title,
  subtitle,
  headerActions,
  children,
}: {
  title: string;
  subtitle?: string;
  headerActions?: ReactNode;
  children: (principal: CurrentPrincipal) => ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();

  const meQuery = useQuery({
    queryKey: opsQueryKeys.me(),
    queryFn: fetchMe,
  });

  const isAuthorizedOperator =
    Boolean(meQuery.data) && meQuery.data?.role !== 'worker';

  const { connectionState } = useOpsStream(isAuthorizedOperator);

  useEffect(() => {
    if (
      meQuery.error instanceof OpsApiError &&
      meQuery.error.isUnauthorized
    ) {
      const next = pathname && pathname !== '/ops' ? `?next=${encodeURIComponent(pathname)}` : '';
      router.replace(`/ops/sign-in${next}`);
    }
  }, [meQuery.error, pathname, router]);

  if (meQuery.isPending) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
        Loading Command Center...
      </div>
    );
  }

  if (meQuery.error || !meQuery.data) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-background p-6 text-center">
        <h1 className="text-lg font-semibold text-foreground">
          Unable to load your Command Center
        </h1>
        <p className="max-w-md text-sm text-muted-foreground">
          {meQuery.error instanceof Error
            ? meQuery.error.message
            : 'Please sign in again to continue.'}
        </p>
        <Button onClick={() => router.replace('/ops/sign-in')}>
          Return to Sign In
        </Button>
      </div>
    );
  }

  if (meQuery.data.role === 'worker') {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-background p-6 text-center">
        <h1 className="text-lg font-semibold text-foreground">
          Mobile App Required
        </h1>
        <p className="max-w-md text-sm text-muted-foreground">
          Workers use the ShiftPulse mobile app to view Shifts, check in on
          site, and review Timesheets.
        </p>
        <Button
          variant="outline"
          onClick={async () => {
            await fetch('/api/ops/auth/sign-out', { method: 'POST' });
            router.replace('/ops/sign-in');
          }}
        >
          Sign out
        </Button>
      </div>
    );
  }

  return (
    <OpsShell
      principal={meQuery.data}
      streamState={connectionState}
      title={title}
      subtitle={subtitle}
      headerActions={headerActions}
    >
      {children(meQuery.data)}
    </OpsShell>
  );
}
