'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { LiveOpsBoard } from '@/components/ops/live-ops-board';
import { OpsWorkspaceGate } from '@/components/ops/ops-workspace-gate';
import {
  approveShift,
  listAttendanceEvents,
  listClientTenants,
  listShifts,
  listWorkSites,
  opsQueryKeys,
  publishShift,
  resolveException,
} from '@/lib/ops/api-client';
import type { CurrentPrincipal } from '@/lib/ops/types';

function LiveOpsBoardConnected({ principal }: { principal: CurrentPrincipal }) {
  const queryClient = useQueryClient();

  const tenantsQuery = useQuery({
    queryKey: opsQueryKeys.clientTenants(),
    queryFn: listClientTenants,
  });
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

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.shifts() });
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.attendance() });
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.timesheets() });
  };

  const resolveMutation = useMutation({
    mutationFn: ({
      shiftId,
      payload,
    }: {
      shiftId: string;
      payload: Parameters<typeof resolveException>[1];
    }) => resolveException(shiftId, payload),
    onSuccess: invalidateAll,
  });

  const approveMutation = useMutation({
    mutationFn: ({
      shiftId,
      payload,
    }: {
      shiftId: string;
      payload: Parameters<typeof approveShift>[1];
    }) => approveShift(shiftId, payload),
    onSuccess: invalidateAll,
  });

  const publishMutation = useMutation({
    mutationFn: ({ shiftId, version }: { shiftId: string; version: number }) =>
      publishShift(shiftId, version),
    onSuccess: invalidateAll,
  });

  if (
    tenantsQuery.isPending ||
    sitesQuery.isPending ||
    shiftsQuery.isPending ||
    eventsQuery.isPending
  ) {
    return (
      <div className="flex flex-1 items-center justify-center p-8 text-sm text-muted-foreground">
        Loading Live Shifts Timeline...
      </div>
    );
  }

  return (
    <LiveOpsBoard
      principal={principal}
      tenants={tenantsQuery.data ?? []}
      sites={sitesQuery.data ?? []}
      shifts={shiftsQuery.data ?? []}
      attendanceEvents={eventsQuery.data ?? []}
      onResolveException={async (shiftId, payload) => {
        await resolveMutation.mutateAsync({ shiftId, payload });
      }}
      onApproveShift={async (shiftId, payload) => {
        await approveMutation.mutateAsync({ shiftId, payload });
      }}
      onPublishShift={async (shiftId, version) => {
        await publishMutation.mutateAsync({ shiftId, version });
      }}
      onConflictRefresh={invalidateAll}
    />
  );
}

export function LiveOpsPageClient() {
  return (
    <OpsWorkspaceGate
      title="Live Shifts Timeline"
      subtitle="Select any Shift on the timeline to inspect check-in details or resolve exceptions below."
    >
      {(principal) => <LiveOpsBoardConnected principal={principal} />}
    </OpsWorkspaceGate>
  );
}
