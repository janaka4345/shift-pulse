# ShiftPulse

Multi-tenant workforce operations platform for managing shift-based workers across physical sites, with offline-first mobile check-ins and automated no-show backfill.

## Language

### Tenancy & Structure

**Organization**:
The top-level operating entity (a staffing agency or parent company) that owns **Client Tenants**, **Workers**, and operational staff.
_Avoid_: Account, company, workspace

**Client Tenant**:
A distinct customer business under an **Organization** with strictly isolated **Work Sites**, **Shifts**, and **Timesheets**. A single-company operator models itself as one **Client Tenant**.
_Avoid_: Client, customer, tenant, branch group

**Work Site**:
A physical location belonging to a **Client Tenant**, defined by a geographic boundary (geofence) and site-specific credential requirements.
_Avoid_: Location, store, branch, venue

### Staffing & Timekeeping

**Shift**:
A scheduled work window at a **Work Site** with a required role, pay rate, and lifecycle state from draft through payroll lock.
_Avoid_: Schedule, slot, assignment

**Timesheet**:
The verified attendance and payable-hours record derived from a completed **Shift** and its check-in/check-out events.
_Avoid_: Timecard, punch log, payroll sheet
