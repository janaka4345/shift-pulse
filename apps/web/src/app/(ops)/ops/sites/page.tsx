'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { OpsWorkspaceGate } from '@/components/ops/ops-workspace-gate';
import { SitesManager } from '@/components/ops/sites-manager';
import {
  createClientTenant,
  createWorkSite,
  deactivateClientTenant,
  listClientTenants,
  listWorkSites,
  opsQueryKeys,
  updateWorkSite,
} from '@/lib/ops/api-client';
import type { CurrentPrincipal } from '@/lib/ops/types';

function SitesConnected({ principal }: { principal: CurrentPrincipal }) {
  const queryClient = useQueryClient();

  const tenantsQuery = useQuery({
    queryKey: opsQueryKeys.clientTenants(),
    queryFn: listClientTenants,
  });
  const sitesQuery = useQuery({
    queryKey: opsQueryKeys.workSites(),
    queryFn: () => listWorkSites(),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({
      queryKey: opsQueryKeys.clientTenants(),
    });
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.workSites() });
  };

  const createTenantMut = useMutation({
    mutationFn: createClientTenant,
    onSuccess: invalidate,
  });
  const deactivateTenantMut = useMutation({
    mutationFn: deactivateClientTenant,
    onSuccess: invalidate,
  });
  const createSiteMut = useMutation({
    mutationFn: createWorkSite,
    onSuccess: invalidate,
  });
  const updateSiteMut = useMutation({
    mutationFn: ({
      siteId,
      input,
    }: {
      siteId: string;
      input: Parameters<typeof updateWorkSite>[1];
    }) => updateWorkSite(siteId, input),
    onSuccess: invalidate,
  });

  if (tenantsQuery.isPending || sitesQuery.isPending) {
    return (
      <div className="p-8 text-center text-sm text-muted-foreground">
        Loading Client Tenants and Work Sites...
      </div>
    );
  }

  return (
    <SitesManager
      principal={principal}
      tenants={tenantsQuery.data ?? []}
      sites={sitesQuery.data ?? []}
      onCreateTenant={async (input) => {
        await createTenantMut.mutateAsync(input);
      }}
      onDeactivateTenant={async (id) => {
        await deactivateTenantMut.mutateAsync(id);
      }}
      onCreateWorkSite={async (input) => {
        await createSiteMut.mutateAsync(input);
      }}
      onUpdateWorkSite={async (siteId, input) => {
        await updateSiteMut.mutateAsync({ siteId, input });
      }}
    />
  );
}

export default function OpsSitesPage() {
  return (
    <OpsWorkspaceGate
      title="Work Sites & Client Tenants"
      subtitle="Manage Client Tenants and configure circular check-in areas (Geofences) for each Work Site."
    >
      {(principal) => <SitesConnected principal={principal} />}
    </OpsWorkspaceGate>
  );
}
