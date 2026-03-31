# Emoti UI/UX Guide

## Goals
- Keep normal-user flow simple: `Home -> Login/Register -> Dashboard`.
- Hide admin complexity from normal users.
- Make system state obvious: auth, role, connection, and errors.
- Keep actions predictable and reversible where possible.

## Personas
- Normal User:
  - Can login, register, use dashboard, logout.
  - Should never need to understand admin settings.
- Admin User:
  - Everything normal user can do.
  - Can access `/admin` for user management.

## Core Flow
1. Home (`/`)
   - If logged out: show `Login` and `Register`.
   - If logged in: show `Go to Dashboard` and `Logout`.
2. Auth (`/login`, `/register`)
   - If already logged in: redirect to `/dashboard`.
   - Require webcam for face flow with clear ON/OFF state.
3. Dashboard (`/dashboard`)
   - Requires valid token (`/auth/me` check).
   - Show role badge (`Admin`/`User`), session state, websocket state.
   - Show `Open Admin Dashboard` only for admins.
4. Admin (`/admin`)
   - Requires valid token and `is_admin=true`.
   - Redirect non-admin to `/dashboard`.
   - Show clear status for loading/error/empty.

## UX Rules
- One source of truth for auth:
  - Use shared auth client helpers (`fetchMe`, `clearAuthTokens`).
- Never show misleading empty states:
  - Distinguish `loading`, `api error`, `access denied`, `empty result`.
- Keep destructive actions guarded:
  - Require explicit confirmation text (`DELETE ALL`).
- Keep controls stable:
  - Webcam toggle must keep consistent size and visual structure.
- Keep viewport-friendly auth forms:
  - Auth card stays within `100vh` and scrolls internally if needed.

## Messaging Standards
- Use plain user-facing language, not implementation details.
- Prefer action-oriented messages:
  - Good: `Admin access required.`
  - Good: `Failed to load users from API (403).`
  - Avoid vague messages like only `No users found` when load failed.

## Admin Visibility Rules
- `ADMIN_USERNAMES` defines admin role mapping.
- Admin dashboard must show:
  - Configured admin usernames.
  - Per-user admin indicator.
  - Counts: total users, admin users, locked users.

## Interaction Patterns
- Primary actions: `.btn.btn-primary`
- Secondary navigation: `.btn.btn-ghost`
- Risk actions: `.btn.btn-warn`
- Status context via chips (`good`, `bad`, neutral).

## Do / Don’t
- Do:
  - Redirect unauthorized users quickly.
  - Keep labels concise and consistent.
  - Show role and current user context.
- Don’t:
  - Expose admin-only links to normal users.
  - Mix API error states with empty-state UI.
  - Require users to infer hidden system state.

## Next Refinement Backlog
- Add per-user admin actions (lock/unlock, reset workflows).
- Add pagination/sort controls to user table.
- Add global app header/nav for fully consistent page structure.
