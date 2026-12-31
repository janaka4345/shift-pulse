# ShiftPulse v2 — Cyan Ops Design System & UI/UX Source of Truth

This directory holds the **approved, implementation-ready UI/UX design system** for ShiftPulse Phase 1 & Phase 2 (Web Command Center + Android Jetpack Compose + iOS SwiftUI), replacing Paper Design as the canonical visual reference.

## Artifacts

| File | Purpose |
|---|---|
| [shiftpulse-theme.css](shiftpulse-theme.css) | Production Tailwind v4 (`@import "tailwindcss";` + `@theme inline`) OKLCH token sheet — Daylight + Dark Ops (`.dark`), 100% sRGB gamut-safe, WCAG 2.2 AA / SC 1.4.11 verified. |
| [design-system.html](design-system.html) | Interactive visual Design System & UI/UX Studio — open directly in any browser to inspect **01 Design System** (swatches, WCAG contrast, Grayscale Proof, typography, controls), **02 Web — Variant B (`W0`–`W5`)**, and **03 Mobile — Field Worker (`M1`–`M4d`)** in Daylight or Dark Ops mode. |

---

## Locked Architectural & Visual Decisions (With Rationale)

1. **90 / 8 / 2 Neutral-Hairline-Cyan Ratio (ISA-101 Calm Surfaces):**
   - 90% neutral surfaces (`#F8FBFB` / `#FFFFFF` Light; `#0B0E0F` / `#121518` / `#1A1F22` stepped Dark), 8% crisp 1px hairlines (`#DBE4E9` structural, `#7C868D` interactive `3.70:1`), 2% surgical cyan (`#58D3DB` filled w/ `#010708` ink `11.35:1`; `#0B696E` text/links `6.44:1`; `#11848B` focus ring `4.46:1`).
   - Normal/verified shifts stay visually quiet so exceptions (`Late`, `Conflict`, `Offline`, `Open`) pop immediately.
2. **WCAG 2.2 SC 1.4.1 — 7-State Semantic Shift & Sync Matrix:**
   - Every state pairs a unique geometric SVG glyph + semantic hue + text label (`>= 6.6:1` Light / `>= 8.1:1` Dark): `Checked In (●)`, `Late (▲)`, `Backfill Active (◎)`, `Open (◌)`, `Offline Pending (◷)`, `Sync Conflict (◆)`, `Completed (✓)`.
   - Steady states never animate; transient pulse (`animate-transient`) is reserved strictly for active sync/backfill and honors `prefers-reduced-motion`.
3. **Typography (`IBM Plex Sans` + `IBM Plex Mono`):**
   - Selected for unmistakable `1` / `I` / `l` distinction in outdoor glare and dense dispatch tables.
   - `tabular-nums` (`@utility tabular-data`) is mandatory on shift windows, variances, geofence distances, timers, and pay rates.
4. **Web Command Center — Variant B (`Icon-Rail Split Timeline`):**
   - `56px` icon-only left rail maximizing horizontal width for multi-site shift timelines (`8h` / `24h` / `7d` horizon + live `"Now"` cursor).
   - Unified hairline-divided KPI strip (zero floating drop-shadow card soup).
   - Docked bottom Exception Triage bar preserving timeline context while showing dual timestamps (`Device Claimed` vs. `Server Received`) and 1-click `Approve Event` / `Trigger Backfill`.
   - Static CWV-gated Public Landing (`W0 /`) + WorkOS identifier-first email login (`W1`).
5. **Mobile Field Worker (`M1`–`M3c` — Compose & SwiftUI Parity):**
   - `48px` cross-platform touch floor, `56px` full-width bottom thumb-zone primary CTAs (Hoober study), `28px` native bottom-sheet radius.
   - Dynamic OS biometric label (`Face ID` / `BiometricPrompt`) with instant PIN/SSO fallback after 2 failed reads (`M1`).
   - High-contrast light outdoor geofence map + solid dark floating pill + thumb-zone `Slide to Check In` (`M3a`).
   - Non-blocking tri-state offline sync queue (`Needs Attention` → `Uploading` → `All Synced`) + scrim-backed dual-timestamp conflict sheet (`M3b`, `M3c`).
6. **Phase 2 Web — Approval & Exception Center (`W4`) & Automations Monitor (`W5`):**
   - **W4 (`Split-Pane Master-Detail Workbench`):** Urgent-first review queue (`< 30m` SLA highlighted) on the left (`350px`) paired with a sticky evidence workbench on the right showing side-by-side `Recorded on Phone` vs. `Received by System` proof, AI Backfill Ranking explanations/warnings/SOP citations, 1-click `Approve` / `Reject`, and explicit `409 Conflict` optimistic-concurrency reload banners.
   - **W5 (`Automations, Sync Monitor & Dev Simulator`):** Live `WF-01`–`WF-04` health tiles, active `WF-03` replacement waves, dual-side Dead-Letter Queue with 1-click audited `Retry Now`, and a dashed-border `DEV ONLY` Workforce Simulator drawer (inert/hidden outside `APP_ENV in {"local", "dev"}` + `SIMULATOR_ENABLED=true`).
7. **Phase 2 Mobile — Push Backfill Claim & Swaps (`M4a`–`M4d`):**
   - **`M4a` (Deep-Linked Offer):** Site, distance, shift hours, pay rate, live expiry countdown, optional overtime-approval notice, and `56px` thumb-zone `Claim This Shift` CTA.
   - **`M4b` (Atomic Claim Outcomes):** Distinct plain-language states for `200 OK` (`Shift Claimed`), `409 Conflict` (`Already Taken` + recovery CTA to other open shifts), and `202` (`Sent for Manager Sign-Off` for overtime overrides).
   - **`M4c` (Open Shifts Inbox Fallback):** Live open offers feed with a non-intrusive `"Push alerts are off — live offers appear here automatically"` banner for denied push permissions or unsigned iOS dev builds.
   - **`M4d` (Shift Swap Sheet):** `28px` native bottom sheet for selecting an eligible coworker and sending a swap request (`Waiting on Manager`).

---

## Plain-Language UI Copy Rule (Zero Technical Jargon)

All user-facing UI labels, buttons, banners, and error messages must speak in **plain operational language**, never internal engineering or vendor names:

| Avoid in User-Facing UI | Use Instead |
|---|---|
| `WorkOS SSO`, `AuthKit`, `SAML 2.0`, `OIDC PKCE` | `Sign in`, `Continue with Company Sign-In`, `Email me a sign-in code` |
| `PostgreSQL RLS` | `Client Data Separation` |
| `ECDSA Signed`, `Hardware-signed` | `Verified check-in`, `Tamper-proof check-in` |
| `SSE Live` | `Live` |
| `Clock skew +14m`, `Sync Conflict` | `Time mismatch (+14 min)` |
| `Device claimed` / `Server received` | `Recorded on phone` / `Received by system` |
| `Trigger Backfill` (when simpler helps) | `Find Replacement` |
| `CWV`, `LCP`, `INP`, `CLS` | Never surface performance metrics in marketing copy |
| `n8n`, `LangGraph`, `pgvector`, `FCM`, `APNs` | `Automations`, `Smart Matching`, `Site Policy`, `Push alerts` |
| `409 Conflict` (raw HTTP status code) | `Already Taken` (mobile claim) / `Updated by another manager` (web approvals) |

---

## Icon Library Standard (`shadcn/ui` + Android + iOS)

- **Selected Library:** **Phosphor Icons** (MIT, free)
- **`shadcn/ui` Setup & Init Note:**
  1. Make sure the `shadcn/ui` skill is installed. If not, install it with:
     ```bash
     npx skills add shadcn/ui
     ```
  2. Create the new Next.js app using:
     ```bash
     npx shadcn@latest init --preset b27GdPXs --base radix --template next
     ```
  3. Ensure **Phosphor Icons** (`@phosphor-icons/react`) is used as the icon library and apply [shiftpulse-theme.css](shiftpulse-theme.css).
- **Why Phosphor Beats Lucide / Tabler / Hugeicons / Remix for ShiftPulse:**
  1. **Native Active/Inactive Parity (`Regular` → `Fill`):** Both iOS HIG and Material Design 3 use **outlined (`regular`)** icons for inactive tabs/nav items and **solid (`fill`)** icons for the active state. Lucide is stroke-only; Phosphor ships 6 weights (`regular`, `bold`, `fill`, etc.) out of the box.
  2. **True 3-Platform Consistency:** Uses the exact same icon silhouettes across Web (`@phosphor-icons/react`), iOS SwiftUI (`PhosphorSwift` SPM package — or native SF Symbols fallback where OS chrome requires it), and Android Jetpack Compose (Phosphor SVG → Android Vector Drawables / `compose-icons`).
  3. **Optical Weight Match:** Phosphor `regular` pairs cleanly with `IBM Plex Sans` at `16px` (Web tables/rail) and `22px` (Mobile bottom navigation).

### Canonical Phase 1 & Phase 2 Icon Mapping (Phosphor)
| UI Concept | Inactive (`regular`) | Active (`fill`) |
|---|---|---|
| Live Timeline / Shifts | `CalendarBlank` | `CalendarBlank` (fill) |
| Check-In / Work Site | `MapPin` | `MapPin` (fill) |
| Saved Offline / Upload | `CloudArrowUp` | `CloudArrowUp` (fill) |
| Profile / Worker | `User` | `User` (fill) |
| Sign In / Security | `ShieldCheck` | `ShieldCheck` (fill) |
| Exception Review | `WarningDiamond` | `WarningDiamond` (fill) |
| Approvals & Exceptions (`W4`) | `Checks` | `Checks` (fill) |
| Automations & Health (`W5`) | `Pulse` | `Pulse` (fill) |
| Open Shifts / Backfill (`M4a`–`M4c`) | `Lightning` | `Lightning` (fill) |
| Shift Swap (`M4d`) | `ArrowsLeftRight` | `ArrowsLeftRight` (fill) |
| Push-Off Fallback Banner | `BellSlash` | `BellSlash` (fill) |
