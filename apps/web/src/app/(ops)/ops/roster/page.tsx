'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { OpsWorkspaceGate } from '@/components/ops/ops-workspace-gate';
import { RosterManager } from '@/components/ops/roster-manager';
import {
  assignShift,
  createShift,
  listClientTenants,
  listShifts,
  listWorkSites,
  opsQueryKeys,
  publishShift,
} from '@/lib/ops/api-client';
import type { CurrentPrincipal } from '@/lib/ops/types';

function RosterConnected({ principal }: { principal: CurrentPrincipal }) {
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

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.shifts() });
  };

  const createShiftMut = useMutation({
    mutationFn: createShift,
    onSuccess: invalidate,
  });
  const publishShiftMut = useMutation({
    mutationFn: ({ id, version }: { id: string; version: number }) =>
      publishShift(id, version),
    onSuccess: invalidate,
  });
  const assignShiftMut = useMutation({
    mutationFn: ({
      id,
      input,
    }: {
      id: string;
      input: { worker_id: string; version: number };
    }) => assignShift(id, input),
    onSuccess: invalidate,
  });

  if (tenantsQuery.isPending || sitesQuery.isPending || shiftsQuery.isPending) {
    return (
      <div className="p-8 text-center text-sm text-muted-foreground">
        Loading Shift Roster...
      </div>
    );
  }

  return (
    <RosterManager
      principal={principal}
      tenants={tenantsQuery.data ?? []}
      sites={sitesQuery.data ?? []}
      shifts={shiftsQuery.data ?? []}
      onCreateShift={async (input) => {
        await createShiftMut.mutateAsync(input);
      }}
      onPublishShift={async (id, version) => {
        await publishShiftMut.mutateAsync({ id, version });
      }}
      onAssignShift={async (id, input) => {
        await assignShiftMut.mutateAsync({ id, input });
      }}
      onConflictRefresh={invalidate}
    />
  );
}

export default function OpsRosterPage() {
  return (
    <OpsWorkspaceGate
      title="Shift Roster"
      subtitle="Create Draft Shifts, publish open Shifts to Workers, or assign Shifts directly."
    >
      {(principal) => <RosterConnected principal={principal} />}
    </OpsWorkspaceGate>
  );
}
