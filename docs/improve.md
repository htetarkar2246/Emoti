# Emoti Improvements

## Purpose
Actionable improvements to make Emoti easier to use, safer to operate, and more maintainable.

## Immediate Improvements (Now)
1. Add per-user admin actions
- Lock/unlock a single user.
- Reset user face profile.
- Impact: avoids destructive “delete all” for routine management.

2. Add audit trail for admin actions
- Log delete-all, lock/unlock, and profile resets.
- Impact: traceability and safer operations.

3. Strengthen route guards
- Ensure `/dashboard` and `/admin` always redirect correctly on expired/missing tokens.
- Impact: cleaner user flow, fewer confusing states.

4. Improve admin feedback
- Keep clear states for loading, access denied, API errors, and empty table.
- Impact: reduces false assumptions like “no users” during API failure.

## Near-Term Improvements (Next)
1. Server-side pagination and sorting for users table.
2. Search filters by role/locked status.
3. Confirm dialogs with cooldown for destructive actions.
4. “Re-auth required” before critical admin operations.

## UX Improvements
1. Add global top navigation shell
- Same header and actions across Home/Auth/Dashboard/Admin.

2. Improve form clarity
- Inline validation messages on Login/Register.
- Better helper text for webcam and face verification.

3. Role clarity
- Show role badge consistently (`User` / `Admin`) on protected pages.

## Reliability Improvements
1. Add backend tests
- `/auth/me` auth behavior.
- `/admin/users` role enforcement.

2. Add frontend tests
- Route redirects.
- Admin visibility logic.
- Session expiration behavior.

3. Add startup validation
- Validate env at startup (`ADMIN_USERNAMES`, `DATABASE_URL`, `REDIS_URL`).

## Security Improvements
1. Add token refresh flow (currently access token-only UX).
2. Add brute-force protection visibility (rate-limit feedback UX).
3. Add optional admin MFA for destructive actions.

## Documentation Improvements
1. Keep `UI/UX.md` and `planning.md` in sync with shipped behavior.
2. Add quick runbook for:
- Redis unavailable
- DB recreated
- Admin access misconfiguration

## Suggested Execution Order
1. Per-user admin actions + audit trail.
2. Route guard hardening + tests.
3. Admin table pagination/filtering.
4. Global navigation + UX polish.
5. Security hardening and re-auth flows.
