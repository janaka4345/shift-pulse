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
A physical location belonging to a **Client Tenant**, defined by a **Geofence** and site-specific credential requirements.
_Avoid_: Location, store, branch, venue

**Geofence**:
A circular geographic boundary around a **Work Site** used to verify whether an **Attendance Event** occurred on site.
_Avoid_: Perimeter, polygon, zone

### Roles & Personas

**Organization Admin**:
An **Organization**-wide administrator who manages **Client Tenants**, **Work Sites**, user roles, and operational settings across the entire **Organization**.
_Avoid_: Superadmin, owner, root user

**Ops Dispatcher**:
An **Organization** operator who monitors live **Shifts** across **Work Sites**, manages no-show backfill, and resolves escalated exceptions.
_Avoid_: Coordinator, scheduler, controller

**Site Manager**:
A manager scoped to one or more **Client Tenants** or **Work Sites** who oversees live attendance, resolves **Exception Reviews**, and approves **Timesheets**.
_Avoid_: Client manager, site supervisor, branch manager

**Payroll Admin**:
A finance operator within an **Organization** who reviews approved **Timesheets**, closes pay periods, and exports payroll and billing records.
_Avoid_: Finance user, billing admin, accountant

**Worker**:
A shift-based individual belonging to an **Organization** who is assigned to or claims **Shifts** across eligible **Work Sites** and submits **Attendance Events**.
_Avoid_: Shift worker, employee, contractor, temp

### Staffing & Timekeeping

**Shift**:
A scheduled work window at a **Work Site** with a required role, pay rate, and lifecycle state from draft through payroll lock.
_Avoid_: Schedule, slot, assignment

**Attendance Event**:
An immutable, timestamped check-in or check-out record submitted by a **Worker** for a **Shift**, capturing location and verification evidence.
_Avoid_: Punch, clock event, log entry

**Exception Review**:
A supervisory review state triggered when an **Attendance Event** or **Shift** violates geofence, timing, or assignment rules and requires human resolution before approval.
_Avoid_: Conflict queue, quarantine, dispute

**Timesheet**:
The verified attendance and payable-hours record derived for a **Worker** from a completed **Shift** and its **Attendance Events**.
_Avoid_: Timecard, punch log, payroll sheet

### Automation & Backfill

**Backfill Offer**:
A time-limited invitation sent to an eligible standby **Worker** to claim an unfilled or at-risk **Shift**.
_Avoid_: Shift alert, broadcast, invite, ping

**Backfill Wave**:
An ordered batch of **Backfill Offers** dispatched together during an automated backfill cascade before escalating to the next tier or an **Ops Dispatcher**.
_Avoid_: Batch, round, tier, blast

**Shift Swap**:
A **Worker**-initiated request to transfer an assigned **Shift** to another eligible **Worker**, requiring **Site Manager** approval before the **Shift** is reassigned.
_Avoid_: Trade, handoff, cover request

**Approval Request**:
A tracked human-in-the-loop review item—covering an **Exception Review**, **Shift Swap**, overtime override, or manual backfill—routed to a **Site Manager** with escalation to an **Ops Dispatcher**.
_Avoid_: Ticket, task, inbox item, pending action

**Dead-Letter Event**:
A failed operational workflow execution or undelivered domain event captured for operator inspection and audited replay.
_Avoid_: Failed job, error log, poison message

**Compliance Gate**:
A deterministic policy check that enforces labor-law, credential, rest-window, and scheduling hard-stops before a **Worker** can be ranked for or assigned to a **Shift**.
_Avoid_: Rule engine, validator, filter

**SOP Document**:
A **Client Tenant**- or **Work Site**-scoped standard operating procedure capturing local staffing preferences, escalation rules, and operational policies.
_Avoid_: Policy doc, playbook, knowledge base article

**Backfill Ranking**:
An ordered list of compliance-eligible standby **Workers** for an at-risk **Shift**, accompanied by human-readable reasons, soft warnings, and any manager-override flags.
_Avoid_: Candidate score, AI recommendation, match list
