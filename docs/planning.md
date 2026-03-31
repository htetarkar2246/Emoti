# Emoti Planning

## Scope
- Stabilize current auth + dashboard + admin user-management flow.
- Improve UX consistency and reduce user confusion.
- Add operational safeguards for admin actions.

## Current Baseline
- Role-aware flow exists (`/auth/me`, admin-gated `/admin`).
- Admin dashboard supports list + delete-all users.
- Auth pages support webcam toggle and session redirects.
- Remaining gap: stronger governance, testability, and polish.

## Milestones

### M1: Flow Stability (High)
- Objective:
  - Ensure all routes behave predictably for logged-in/logged-out/admin/non-admin states.
- Tasks:
  - Validate redirects on `/`, `/login`, `/register`, `/dashboard`, `/admin`.
  - Normalize all auth/session errors to user-facing messages.
  - Add API timeout/retry handling for `/auth/me` and admin list.
- Deliverable:
  - Consistent route/state behavior matrix.
- Exit Criteria:
  - No ambiguous state (e.g., empty table shown for API error).

### M2: Admin Safety (High)
- Objective:
  - Make destructive operations safe and auditable.
- Tasks:
  - Add soft confirmation + cooldown for delete-all users.
  - Add security event logs for admin operations.
  - Prevent self-lockout edge cases when deleting all users.
- Deliverable:
  - Safe admin operation flow with logs.
- Exit Criteria:
  - All destructive actions require explicit confirmation and log event.

### M3: User Management Features (Medium)
- Objective:
  - Move from bulk-only action to manageable per-user control.
- Tasks:
  - Add lock/unlock per user.
  - Add reset face-profile flow (admin and self-service variant).
  - Add search + sort + pagination server-side.
- Deliverable:
  - Full admin user table actions.
- Exit Criteria:
  - Admin can manage individual users without DB scripts.

### M4: UX Polish (Medium)
- Objective:
  - Improve visual hierarchy and comprehension speed.
- Tasks:
  - Add global top navigation/header.
  - Improve spacing/typography consistency across pages.
  - Add inline helper text for key actions.
- Deliverable:
  - Unified app shell and polished page layouts.
- Exit Criteria:
  - Major pages share consistent layout + controls.

### M5: Quality & Reliability (High)
- Objective:
  - Prevent regressions and setup friction.
- Tasks:
  - Add frontend test coverage for route guards and admin visibility.
  - Add backend tests for `/auth/me` and `/admin/users` authorization.
  - Add startup health-check troubleshooting section to docs.
- Deliverable:
  - Automated validation for critical flows.
- Exit Criteria:
  - Core auth/admin flows covered by tests and passing.

## Priority Queue (Next 2 Weeks)
1. Add per-user lock/unlock actions in admin dashboard.
2. Add audit logging for admin delete-all action.
3. Add route behavior tests (frontend + backend).
4. Add global header nav with role-aware links.

## Risk Register
- Misconfigured `.env` causes admin access confusion.
  - Mitigation: strict startup validation for `ADMIN_USERNAMES`.
- Redis/Postgres local setup instability.
  - Mitigation: clear runbook + readiness checks.
- Destructive admin operations.
  - Mitigation: confirmation + audit + least privilege.

## Definition of Done
- Feature behavior documented.
- UI state handling includes loading/error/empty/success.
- Role/permission checks on both frontend and backend.
- Manual verification steps included.
- No regressions in login/register/dashboard/admin flow.
