# Emoti System Workflow

## Services
- `frontend` (Next.js): UI for register/login/dashboard.
- `backend` (FastAPI): auth, control, dashboard APIs.
- `postgres`: persistent relational data.
- `redis`: short-lived auth/control state and rate-limits.

## Runtime Order
1. Start Postgres.
2. Start Redis.
3. Start backend (`uvicorn`).
4. Start frontend (`next dev`).

## Environment Placement
- Source template: root `.env.example`
- Runtime backend file: `backend/.env`

## Auth Flow
1. `POST /auth/register`
2. `POST /auth/login` -> `pre_auth_token`
3. `POST /auth/liveness`
4. `POST /auth/face-verify` -> access + refresh tokens

## Operational Checks
- `GET /health` for liveness
- `GET /health/ready` for database/redis readiness

## Security Defaults
- `ALLOW_BOOTSTRAP_USER=false` in non-dev setups
- `JWT_SECRET` must be long random value
- `CORS_ORIGINS` restricted to known frontend origins
