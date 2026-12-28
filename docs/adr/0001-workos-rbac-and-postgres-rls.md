# Split WorkOS Coarse Org RBAC from PostgreSQL Hierarchical Scope Grants & RLS

We map each ShiftPulse **Organization** 1:1 to a WorkOS Organization with five canonical roles (`org_admin`, `ops_dispatcher`, `site_manager`, `payroll_admin`, `worker`) and concise `resource:action` JWT permissions, while enforcing **Client Tenant** and **Work Site** authorization in PostgreSQL (`user_scope_grants`, cached 60s in Redis) backed by PostgreSQL Row-Level Security (RLS) on every tenant-owned table.

WorkOS enforces a hard 3,072-byte JWT size limit (`token_too_big`), and **Workers** and **Site Managers** rotate across dozens or hundreds of **Work Sites** and **Client Tenants**. Keeping fine-grained scope grants in PostgreSQL avoids JWT bloat and stale site access, while RLS (`SET LOCAL app.org_id` per transaction on a non-bypass DB role) guarantees that a missing application `WHERE org_id = ...` filter can never leak cross-organization data.

## Considered Options

- **WorkOS Organization per Client Tenant:** Rejected because staffing-agency **Workers** and **Ops Dispatchers** operate across multiple **Client Tenants** in the same day; modeling each client as a WorkOS Organization would force constant org-switching and duplicate worker memberships.
- **Embed Client Tenant / Work Site IDs in WorkOS JWT claims:** Rejected because unbounded site lists breach WorkOS's 3,072-byte JWT limit and remain stale until token expiry.
- **Application-only `org_id` filtering without PostgreSQL RLS:** Rejected because a single omitted `WHERE` clause in a query or background job would risk cross-tenant data exposure.

## Consequences

- Every tenant-owned table carries `org_id` and an RLS policy bound to `current_setting('app.org_id', true)`.
- FastAPI must connect with a non-superuser, `NOBYPASSRLS` PostgreSQL role and execute `SET LOCAL app.org_id = :org_id` at the start of every request transaction.
- `site_manager` access is gated by `user_scope_grants (org_id, user_id, client_tenant_id, work_site_id)` (with `NULL` as wildcard within parent tier), while `worker` access is scoped to `worker_id = current_user.id` for personal records plus `org_id` for claimable `PUBLISHED` shifts.
- External client enterprise SSO (dedicated WorkOS Organization per client) is explicitly deferred; if needed later, it can be layered via a `client_tenant_org_links` mapping without changing core RBAC.
