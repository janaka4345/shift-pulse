'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { ExceptionsManager } from '@/components/ops/exceptions-manager';
import { OpsWorkspaceGate } from '@/components/ops/ops-workspace-gate';
import {
  listAttendanceEvents,
  listShifts,
  listWorkSites,
  opsQueryKeys,
  resolveException,
} from '@/lib/ops/api-client';
import { hasPermission } from '@/lib/ops/mappers';
import type { CurrentPrincipal } from '@/lib/ops/types';

function ExceptionsConnected({ principal }: { principal: CurrentPrincipal }) {
  const queryClient = useQueryClient();

  const sitesQuery = useQuery({
    queryKey: opsQueryKeys.workSites(),
    queryFn: () => listWorkSites(),
  });
  const shiftsQuery = useQuery({
    queryKey: opsQueryKeys.shifts(),
    queryFn: () => listShifts(),
  });
  const eventsQuery = useQuery({
    queryKey: opsQueryKeys.attendance(),
    queryFn: () => listAttendanceEvents(),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.shifts() });
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.attendance() });
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.timesheets() });
  };

  const resolveMut = useMutation({
    mutationFn: ({
      shiftId,
      payload,
    }: {
      shiftId: string;
      payload: Parameters<typeof resolveException>[1];
    }) => resolveException(shiftId, payload),
    onSuccess: invalidate,
  });

  if (sitesQuery.isPending || shiftsQuery.isPending || eventsQuery.isPending) {
    return (
      <div className="p-8 text-center text-sm text-muted-foreground">
        Loading Exception Reviews...
      </div>
    );
  }

  return (
    <ExceptionsManager
      principal={principal}
      sites={sitesQuery.data ?? []}
      shifts={shiftsQuery.data ?? []}
      attendanceEvents={eventsQuery.data ?? []}
      onResolveException={async (shiftId, payload) => {
        await resolveMut.mutateAsync({ shiftId, payload });
      }}
      onConflictRefresh={invalidate}
    />
  );
}

export default function OpsExceptionsPage() {
  return (
    <OpsWorkspaceGate
      title="Exception Reviews"
      subtitle="Review out-of-area check-ins and time mismatches with dual timestamps before approving."
    >
      {(principal) =>
        hasPermission(principal, 'exception:read') ? (
          <ExceptionsConnected principal={principal} />
        ) : (
          <div className="p-8 text-center text-sm text-muted-foreground">
            Your role does not include access to Exception Reviews.
          </div>
        )
      }
    </OpsWorkspaceGate>
  );
}
