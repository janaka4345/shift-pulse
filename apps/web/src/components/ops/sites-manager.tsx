'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { MapPin, Plus } from '@phosphor-icons/react';

import { Button } from '@/components/ui/button';
import { hasPermission } from '@/lib/ops/mappers';
import type {
  ClientTenant,
  CurrentPrincipal,
  WorkSite,
} from '@/lib/ops/types';

export interface SitesManagerProps {
  principal: CurrentPrincipal;
  tenants: ClientTenant[];
  sites: WorkSite[];
  onCreateTenant: (input: { name: string; slug: string }) => Promise<void>;
  onDeactivateTenant: (tenantId: string) => Promise<void>;
  onCreateWorkSite: (input: {
    client_tenant_id: string;
    name: string;
    address: string;
    latitude: number;
    longitude: number;
    radius_meters: number;
    timezone: string;
  }) => Promise<void>;
  onUpdateWorkSite: (
    siteId: string,
    input: Partial<{
      name: string;
      address: string;
      latitude: number;
      longitude: number;
      radius_meters: number;
      timezone: string;
    }>,
  ) => Promise<void>;
}

export function SitesManager({
  principal,
  tenants,
  sites,
  onCreateTenant,
  onDeactivateTenant,
  onCreateWorkSite,
  onUpdateWorkSite,
}: SitesManagerProps) {
  const canWriteTenants = hasPermission(principal, 'tenant:write');
  const canWriteSites = hasPermission(principal, 'site:write');

  const [selectedSiteId, setSelectedSiteId] = useState<string | null>(
    sites[0]?.id ?? null,
  );
  const selectedSite =
    sites.find((s) => s.id === selectedSiteId) ?? sites[0] ?? null;

  // Tenant create state
  const [tenantName, setTenantName] = useState('');
  const [tenantSlug, setTenantSlug] = useState('');

  // Work Site create state
  const [showNewSite, setShowNewSite] = useState(false);
  const [newSiteTenantId, setNewSiteTenantId] = useState(tenants[0]?.id ?? '');
  const [newSiteName, setNewSiteName] = useState('');
  const [newSiteAddress, setNewSiteAddress] = useState('');
  const [newSiteLat, setNewSiteLat] = useState('12.9716');
  const [newSiteLng, setNewSiteLng] = useState('77.5946');
  const [newSiteRadius, setNewSiteRadius] = useState(100);
  const [newSiteTimezone, setNewSiteTimezone] = useState('UTC');

  // Selected site geofence editor
  const [editName, setEditName] = useState<string>(selectedSite?.name ?? '');
  const [editRadius, setEditRadius] = useState<number>(
    selectedSite?.radius_meters ?? 100,
  );
  const [editLat, setEditLat] = useState<string>(
    selectedSite ? String(selectedSite.latitude) : '12.9716',
  );
  const [editLng, setEditLng] = useState<string>(
    selectedSite ? String(selectedSite.longitude) : '77.5946',
  );
  const [editAddress, setEditAddress] = useState<string>(
    selectedSite?.address ?? '',
  );
  const [editTimezone, setEditTimezone] = useState<string>(
    selectedSite?.timezone ?? 'UTC',
  );
  const [feedback, setFeedback] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Sync editor fields whenever the active Work Site changes (e.g., first site created)
  useEffect(() => {
    if (!selectedSite) return;
    setEditName(selectedSite.name);
    setEditRadius(selectedSite.radius_meters);
    setEditLat(String(selectedSite.latitude));
    setEditLng(String(selectedSite.longitude));
    setEditAddress(selectedSite.address);
    setEditTimezone(selectedSite.timezone);
  }, [
    selectedSite?.id,
    selectedSite?.name,
    selectedSite?.radius_meters,
    selectedSite?.latitude,
    selectedSite?.longitude,
    selectedSite?.address,
    selectedSite?.timezone,
  ]);

  const selectSite = (site: WorkSite) => {
    setSelectedSiteId(site.id);
    setEditName(site.name);
    setEditRadius(site.radius_meters);
    setEditLat(String(site.latitude));
    setEditLng(String(site.longitude));
    setEditAddress(site.address);
    setEditTimezone(site.timezone);
    setFeedback(null);
  };

  const handleDeactivateTenant = async (tenantId: string) => {
    setBusy(true);
    setFeedback(null);
    try {
      await onDeactivateTenant(tenantId);
      setFeedback('Client Tenant deactivated.');
    } catch (err) {
      setFeedback(
        err instanceof Error ? err.message : 'Unable to deactivate Client Tenant.',
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCreateTenant = async (e: FormEvent) => {
    e.preventDefault();
    if (!tenantName.trim()) return;
    setBusy(true);
    setFeedback(null);
    try {
      const slug =
        tenantSlug.trim() ||
        tenantName
          .trim()
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, '-')
          .replace(/^-|-$/g, '');
      await onCreateTenant({ name: tenantName.trim(), slug });
      setTenantName('');
      setTenantSlug('');
      setFeedback('Client Tenant added.');
    } catch (err) {
      setFeedback(
        err instanceof Error ? err.message : 'Unable to add Client Tenant.',
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCreateSite = async (e: FormEvent) => {
    e.preventDefault();
    const tenantId = newSiteTenantId || tenants[0]?.id;
    if (!tenantId || !newSiteName.trim() || !newSiteAddress.trim()) return;
    setBusy(true);
    setFeedback(null);
    try {
      await onCreateWorkSite({
        client_tenant_id: tenantId,
        name: newSiteName.trim(),
        address: newSiteAddress.trim(),
        latitude: Number(newSiteLat),
        longitude: Number(newSiteLng),
        radius_meters: newSiteRadius,
        timezone: newSiteTimezone.trim() || 'UTC',
      });
      setNewSiteName('');
      setNewSiteAddress('');
      setShowNewSite(false);
      setFeedback('Work Site created with circular Geofence.');
    } catch (err) {
      setFeedback(
        err instanceof Error ? err.message : 'Unable to create Work Site.',
      );
    } finally {
      setBusy(false);
    }
  };

  const handleSaveGeofence = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedSite) return;
    setBusy(true);
    setFeedback(null);
    try {
      await onUpdateWorkSite(selectedSite.id, {
        name: editName.trim() || selectedSite.name,
        address: editAddress.trim() || selectedSite.address,
        latitude: Number(editLat),
        longitude: Number(editLng),
        radius_meters: editRadius,
        timezone: editTimezone.trim() || selectedSite.timezone,
      });
      setFeedback('Work Site check-in area updated.');
    } catch (err) {
      setFeedback(
        err instanceof Error ? err.message : 'Unable to update Work Site.',
      );
    } finally {
      setBusy(false);
    }
  };

  const tenantNameById = new Map(tenants.map((t) => [t.id, t.name]));
  const visualRadius = Math.max(24, Math.min(72, Math.round(editRadius * 0.35)));

  return (
    <div className="flex flex-1 flex-col gap-6 p-5">
      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-border bg-card px-4 py-2.5 text-xs font-medium text-foreground"
        >
          {feedback}
        </div>
      )}

      {/* Client Tenants Panel */}
      <section className="rounded-xl border border-border bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3.5">
          <div>
            <h2 className="text-sm font-semibold text-foreground">
              Client Tenants
            </h2>
            <p className="text-xs text-muted-foreground">
              Each Client Tenant keeps its Work Sites, Shifts, and Timesheets
              strictly separated.
            </p>
          </div>
          <span className="text-xs text-muted-foreground tabular-data">
            {tenants.length} total
          </span>
        </div>

        <div className="divide-y divide-border">
          {tenants.map((tenant) => (
            <div
              key={tenant.id}
              className="flex flex-wrap items-center justify-between gap-3 px-5 py-3"
            >
              <div>
                <div className="text-sm font-medium text-foreground">
                  {tenant.name}
                </div>
                <div className="text-xs text-muted-foreground tabular-data">
                  {tenant.slug} · {tenant.is_active ? 'Active' : 'Inactive'}
                </div>
              </div>
              {canWriteTenants && tenant.is_active && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => void handleDeactivateTenant(tenant.id)}
                >
                  Deactivate
                </Button>
              )}
            </div>
          ))}
        </div>

        {canWriteTenants && (
          <form
            onSubmit={handleCreateTenant}
            className="flex flex-wrap items-end gap-3 border-t border-border bg-card px-5 py-3.5"
          >
            <div className="min-w-[200px] flex-1 space-y-1">
              <label
                htmlFor="new-tenant-name"
                className="block text-xs font-medium text-foreground"
              >
                Client Tenant name
              </label>
              <input
                id="new-tenant-name"
                type="text"
                required
                value={tenantName}
                onChange={(e) => setTenantName(e.target.value)}
                placeholder="Harbor Cold Logistics"
                className="h-9 w-full rounded-md border border-border-strong bg-input px-3 text-xs text-foreground"
              />
            </div>
            <div className="w-48 space-y-1">
              <label
                htmlFor="new-tenant-slug"
                className="block text-xs font-medium text-foreground"
              >
                Short code
              </label>
              <input
                id="new-tenant-slug"
                type="text"
                value={tenantSlug}
                onChange={(e) => setTenantSlug(e.target.value)}
                placeholder="harbor-cold"
                className="h-9 w-full rounded-md border border-border-strong bg-input px-3 text-xs text-foreground tabular-data"
              />
            </div>
            <Button type="submit" size="sm" disabled={busy}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add Client Tenant
            </Button>
          </form>
        )}
      </section>

      {/* Work Sites & Circular Geofence Split Panel (Variant B W3) */}
      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <section className="overflow-hidden rounded-xl border border-border bg-surface">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-5 py-3.5">
            <div>
              <h2 className="text-sm font-semibold text-foreground">
                Work Sites &amp; Check-In Areas
              </h2>
              <p className="text-xs text-muted-foreground">
                Select a Work Site to inspect or adjust its circular Geofence.
              </p>
            </div>
            {canWriteSites && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => setShowNewSite((v) => !v)}
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                {showNewSite ? 'Cancel' : 'New Work Site'}
              </Button>
            )}
          </div>

          {showNewSite && canWriteSites && (
            <form
              onSubmit={handleCreateSite}
              className="grid gap-3 border-b border-border bg-card p-5 sm:grid-cols-2"
            >
              <div className="space-y-1">
                <label className="block text-xs font-medium">
                  Client Tenant
                </label>
                <select
                  value={newSiteTenantId || tenants[0]?.id || ''}
                  onChange={(e) => setNewSiteTenantId(e.target.value)}
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs"
                >
                  {tenants.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label className="block text-xs font-medium">
                  Work Site name
                </label>
                <input
                  type="text"
                  required
                  value={newSiteName}
                  onChange={(e) => setNewSiteName(e.target.value)}
                  placeholder="Metro Depot B2"
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs"
                />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <label className="block text-xs font-medium">Address</label>
                <input
                  type="text"
                  required
                  value={newSiteAddress}
                  onChange={(e) => setNewSiteAddress(e.target.value)}
                  placeholder="220 Freight Ave"
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs"
                />
              </div>
              <div className="space-y-1">
                <label className="block text-xs font-medium">Latitude</label>
                <input
                  type="number"
                  step="any"
                  required
                  value={newSiteLat}
                  onChange={(e) => setNewSiteLat(e.target.value)}
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
                />
              </div>
              <div className="space-y-1">
                <label className="block text-xs font-medium">Longitude</label>
                <input
                  type="number"
                  step="any"
                  required
                  value={newSiteLng}
                  onChange={(e) => setNewSiteLng(e.target.value)}
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
                />
              </div>
              <div className="space-y-1">
                <label className="block text-xs font-medium">
                  Check-in radius (meters)
                </label>
                <input
                  type="number"
                  min={25}
                  max={5000}
                  value={newSiteRadius}
                  onChange={(e) => setNewSiteRadius(Number(e.target.value))}
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
                />
              </div>
              <div className="space-y-1">
                <label className="block text-xs font-medium">Timezone</label>
                <input
                  type="text"
                  value={newSiteTimezone}
                  onChange={(e) => setNewSiteTimezone(e.target.value)}
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
                />
              </div>
              <div className="sm:col-span-2">
                <Button type="submit" size="sm" disabled={busy}>
                  Create Work Site
                </Button>
              </div>
            </form>
          )}

          <div className="divide-y divide-border">
            {sites.map((site) => {
              const active = site.id === selectedSite?.id;
              return (
                <button
                  key={site.id}
                  type="button"
                  onClick={() => selectSite(site)}
                  aria-pressed={active}
                  className={`flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left transition-colors ${
                    active ? 'bg-accent/70' : 'hover:bg-muted/60'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
                      <MapPin
                        className="h-4 w-4 shrink-0 text-primary-text"
                        weight={active ? 'fill' : 'regular'}
                        aria-hidden="true"
                      />
                      <span className="truncate">{site.name}</span>
                    </div>
                    <div className="mt-0.5 text-xs text-muted-foreground">
                      {tenantNameById.get(site.client_tenant_id) ??
                        'Client Tenant'}{' '}
                      · {site.address}
                    </div>
                    <div className="mt-0.5 text-[11px] text-muted-foreground tabular-data">
                      {site.latitude.toFixed(4)}, {site.longitude.toFixed(4)} ·{' '}
                      {site.timezone}
                    </div>
                  </div>
                  <span className="shrink-0 rounded-full border border-border bg-card px-2.5 py-0.5 text-xs font-semibold text-primary-text tabular-data">
                    {site.radius_meters}m
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        {/* Right: Circular Geofence Configuration Card */}
        <aside className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-5">
          <div>
            <h2 className="text-sm font-semibold text-foreground">
              Check-In Area (Geofence)
            </h2>
            <p className="text-xs text-muted-foreground">
              {selectedSite
                ? selectedSite.name
                : 'Select a Work Site to configure its check-in area.'}
            </p>
          </div>

          <div className="flex items-center justify-center rounded-lg border border-border bg-card p-4">
            <svg
              viewBox="0 0 180 180"
              className="h-44 w-44"
              role="img"
              aria-label={`Circular check-in area with ${editRadius} meter radius`}
            >
              <circle
                cx="90"
                cy="90"
                r={visualRadius}
                fill="var(--status-backfill-bg)"
                stroke="var(--primary-text)"
                strokeWidth="2"
                strokeDasharray="4 3"
              />
              <circle cx="90" cy="90" r="6" fill="var(--primary-text)" />
            </svg>
          </div>

          {selectedSite && (
            <form onSubmit={handleSaveGeofence} className="space-y-3">
              <div className="space-y-1">
                <label htmlFor="edit-site-name" className="block text-xs font-medium">
                  Work Site name
                </label>
                <input
                  id="edit-site-name"
                  type="text"
                  disabled={!canWriteSites}
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="edit-site-address" className="block text-xs font-medium">
                  Address
                </label>
                <input
                  id="edit-site-address"
                  type="text"
                  disabled={!canWriteSites}
                  value={editAddress}
                  onChange={(e) => setEditAddress(e.target.value)}
                  className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs"
                />
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <label htmlFor="geofence-radius" className="font-medium">
                    Check-in distance
                  </label>
                  <span className="font-semibold text-primary-text tabular-data">
                    {editRadius}m
                  </span>
                </div>
                <input
                  id="geofence-radius"
                  type="range"
                  min={25}
                  max={500}
                  step={5}
                  disabled={!canWriteSites}
                  value={Math.min(500, Math.max(25, editRadius))}
                  onChange={(e) => setEditRadius(Number(e.target.value))}
                  className="w-full accent-[var(--primary-text)]"
                />
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label htmlFor="edit-lat" className="block text-xs font-medium">
                    Latitude
                  </label>
                  <input
                    id="edit-lat"
                    type="number"
                    step="any"
                    disabled={!canWriteSites}
                    value={editLat}
                    onChange={(e) => setEditLat(e.target.value)}
                    className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="edit-lng" className="block text-xs font-medium">
                    Longitude
                  </label>
                  <input
                    id="edit-lng"
                    type="number"
                    step="any"
                    disabled={!canWriteSites}
                    value={editLng}
                    onChange={(e) => setEditLng(e.target.value)}
                    className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
                  />
                </div>
              </div>

              {canWriteSites && (
                <Button type="submit" className="w-full" disabled={busy}>
                  Save Check-In Area
                </Button>
              )}
            </form>
          )}
        </aside>
      </div>
    </div>
  );
}
