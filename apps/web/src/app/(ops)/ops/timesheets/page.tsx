'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { OpsWorkspaceGate } from '@/components/ops/ops-workspace-gate';
import { TimesheetsManager } from '@/components/ops/timesheets-manager';
import {
  approveShift,
  listShifts,
  listTimesheets,
  listWorkSites,
  opsQueryKeys,
} from '@/lib/ops/api-client';
import type { CurrentPrincipal } from '@/lib/ops/types';

function TimesheetsConnected({ principal }: { principal: CurrentPrincipal }) {
  const queryClient = useQueryClient();

  const sitesQuery = useQuery({
    queryKey: opsQueryKeys.workSites(),
    queryFn: () => listWorkSites(),
  });
  const shiftsQuery = useQuery({
    queryKey: opsQueryKeys.shifts(),
    queryFn: () => listShifts(),
  });
  const timesheetsQuery = useQuery({
    queryKey: opsQueryKeys.timesheets(),
    queryFn: listTimesheets,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.timesheets() });
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.shifts() });
  };

  const approveMut = useMutation({
    mutationFn: ({
      shiftId,
      payload,
    }: {
      shiftId: string;
      payload: { shift_version: number; timesheet_version: number };
    }) => approveShift(shiftId, payload),
    onSuccess: invalidate,
  });

  if (
    sitesQuery.isPending ||
    shiftsQuery.isPending ||
    timesheetsQuery.isPending
  ) {
    return (
      <div className="p-8 text-center text-sm text-muted-foreground">
        Loading Timesheets...
      </div>
    );
  }

  return (
    <TimesheetsManager
      principal={principal}
      sites={sitesQuery.data ?? []}
      shifts={shiftsQuery.data ?? []}
      timesheets={timesheetsQuery.data ?? []}
      onApproveTimesheet={async (shiftId, payload) => {
        await approveMut.mutateAsync({ shiftId, payload });
      }}
      onConflictRefresh={invalidate}
    />
  );
}

export default function OpsTimesheetsPage() {
  return (
    <OpsWorkspaceGate
      title="Timesheets"
      subtitle="Verify payable hours from completed Shifts and approve Timesheets for payroll."
    >
      {(principal) => <TimesheetsConnected principal={principal} />}
    </OpsWorkspaceGate>
  );
}
