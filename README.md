# Emoti

Emoti is a full-stack AIoT demo that connects a Next.js dashboard, a FastAPI backend, and an ESP32 robot display.

## Stack

- `backend/`: FastAPI API, auth, control websocket, robot command APIs
- `frontend/`: Next.js App Router dashboard and admin UI
- `firmware/`: ESP32 sketches for OLED robot eyes
- `infra/`: Docker Compose for Postgres, Redis, backend, and frontend

## What Works

- Frontend signs live control packets with HMAC and connects to `/api/control/live`
- Backend validates signed control packets and exposes `/api/*` aliases
- Robot commands are persisted and available to ESP32 polling at `GET /api/robot/command`
- Frontend lint runs non-interactively
- Backend smoke tests cover health and control signature validation

## Environment

Use `.env.example` as the shared reference file, then create the runtime env files that each app actually loads:

- `backend/.env` for FastAPI
- `frontend/.env.local` for Next.js public variables

macOS / Linux:

```bash
cp .env.example backend/.env
cat > frontend/.env.local <<'EOF'
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
NEXT_PUBLIC_WS_BASE_URL=ws://localhost:8000/api
NEXT_PUBLIC_CONTROL_HMAC_SECRET=replace-with-the-same-control-hmac-secret
EOF
```

Windows PowerShell:

```powershell
Copy-Item .env.example backend/.env
@"
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
NEXT_PUBLIC_WS_BASE_URL=ws://localhost:8000/api
NEXT_PUBLIC_CONTROL_HMAC_SECRET=replace-with-the-same-control-hmac-secret
"@ | Set-Content frontend/.env.local
```

Important variables:

```env
JWT_SECRET=replace-with-a-long-random-jwt-secret
CONTROL_HMAC_SECRET=replace-with-a-long-random-control-hmac-secret
NEXT_PUBLIC_CONTROL_HMAC_SECRET=replace-with-the-same-control-hmac-secret
ROBOT_WS_TOKEN=replace-with-a-long-random-robot-token
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
NEXT_PUBLIC_WS_BASE_URL=ws://localhost:8000/api
ROBOT_DEFAULT_ID=robot-1
DATABASE_URL=postgresql+psycopg://emoti:emoti_dev_password@localhost:5432/emoti
REDIS_URL=redis://localhost:6379/0
STREAM_SOURCE_MODE=proxy
STREAM_SOURCE_URL=http://<camera-host>:8080/video
USB_CAMERA_INDEX=0
USB_CAMERA_WIDTH=640
USB_CAMERA_HEIGHT=480
USB_CAMERA_FPS=15
```

`CONTROL_HMAC_SECRET` and `NEXT_PUBLIC_CONTROL_HMAC_SECRET` must match for live control signing to work.
`CORS_ORIGINS` can stay as a comma-separated list in `backend/.env`.

## Run Locally

### Step By Step (Mac)

1. Open Terminal and go to the project:

```bash
cd /Users/htetarkar2246/Desktop/B115-CRP/Emoti/Emoti
```

2. Create the backend and frontend env files:

```bash
cp .env.example backend/.env
cat > frontend/.env.local <<'EOF'
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
NEXT_PUBLIC_WS_BASE_URL=ws://localhost:8000/api
NEXT_PUBLIC_CONTROL_HMAC_SECRET=replace-with-the-same-control-hmac-secret
EOF
```

3. Edit `backend/.env` and replace the placeholder secrets:

```env
JWT_SECRET=replace-with-a-long-random-jwt-secret
CONTROL_HMAC_SECRET=replace-with-a-long-random-control-hmac-secret
ROBOT_WS_TOKEN=replace-with-a-long-random-robot-token
```

4. Copy the same control secret into `frontend/.env.local`:

```env
NEXT_PUBLIC_CONTROL_HMAC_SECRET=replace-with-the-same-control-hmac-secret
```

5. If your Mac already uses Postgres on port `5432`, create or reuse a separate local cluster for this project and point `DATABASE_URL` to it. Example:

```env
DATABASE_URL=postgresql+psycopg://emoti@127.0.0.1:55432/emoti
```

6. Start Redis:

```bash
brew services start redis
```

7. Start the local Postgres cluster for this project if you are using the separate `55432` setup:

```bash
/opt/homebrew/opt/postgresql@15/bin/pg_ctl -D /Users/htetarkar2246/Desktop/B115-CRP/Emoti/Emoti/.local/pg15data -l /Users/htetarkar2246/Desktop/B115-CRP/Emoti/Emoti/.local/pg15log/server.log -o "-p 55432" start
```

8. Open a terminal for the backend and create the virtual environment in `backend/` if needed:

```bash
cd /Users/htetarkar2246/Desktop/B115-CRP/Emoti/Emoti/backend
/opt/homebrew/bin/python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

9. Start the backend:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

10. Open a second terminal for the frontend:

```bash
cd /Users/htetarkar2246/Desktop/B115-CRP/Emoti/Emoti/frontend
npm install
npm run dev
```

11. Open the app in your browser:

- `http://localhost:3000`
- `http://localhost:8000/health`
- `http://localhost:8000/ready`

12. Allow browser camera access when prompted. On Mac, login/register/local emotion camera use the built-in camera through the browser.

13. The first account you register becomes the admin account. Every later account is a regular user.

14. If you see `address already in use` on `8000`, `3000`, or `5173`, clear the busy port first:

```bash
kill -9 $(lsof -ti :8000)
kill -9 $(lsof -ti :3000)
kill -9 $(lsof -ti :5173)
```

### Backend

macOS / Linux:

```bash
cd backend
/opt/homebrew/bin/python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Windows:

```powershell
cd backend
py -3.11 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

If `5432` is already occupied on macOS, run a separate local Postgres instance for this repo on another port such as `55432`, then update `DATABASE_URL` in `backend/.env`.

Backend startup now self-heals partial schema loss by recreating any missing app tables defined in the SQLAlchemy metadata. If a couple of tables were dropped, restart the backend, confirm `GET /ready` returns a healthy database check, then retry the user action.

If you need to recreate missing tables without a full backend restart:

```bash
cd backend
source venv/bin/activate
python scripts/create_missing_tables.py
```

If you need a clean rollout, wipe all existing users in a separate terminal after `.env` is configured:

```bash
cd backend
source venv/bin/activate
python scripts/wipe_users.py
```

After the wipe, fresh registration is enabled again. The first account registered becomes the admin account. All later registrations are regular users.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Validation

```bash
cd frontend
npm run lint
npm run build
npm run test:camera-selection

cd ..
backend/venv/bin/python -m pytest backend/tests/test_api.py -q

cd backend
source venv/bin/activate
pytest -q
```

## Run With Docker

```bash
cd infra
docker compose up --build
```

Services:

- Frontend: `http://localhost:3001`
- Backend health: `http://localhost:8001/health`
- Backend ready: `http://localhost:8001/ready`
- Postgres from your host: `127.0.0.1:55432`
- Redis from your host: `127.0.0.1:6380`

`/ready` now reports database reachability and whether any required app tables are still missing.

Compose now injects container-safe backend URLs:

- Postgres via `postgres:5432`
- Redis via `redis:6379`
- Frontend build args for `NEXT_PUBLIC_*` values

Docker defaults use alternate host ports so the compose stack can run alongside local macOS services:

- `3001 -> frontend`
- `8001 -> api`
- `55432 -> postgres`
- `6380 -> redis`

## Main API Endpoints

### Health

- `GET /health`
- `GET /ready`
- `GET /api/health`
- `GET /api/ready`

### Auth

- `POST /api/auth/register`
- `POST /api/auth/login`
- `POST /api/auth/liveness`
- `POST /api/auth/face-verify`
- `POST /api/auth/refresh`
- `GET /api/auth/me`

### Control

- `POST /api/control/session/start`
- `WS /api/control/live`

Control websocket packet format:

```json
{
  "session_id": "12",
  "seq": 1,
  "ts": 1735689600000,
  "cmd": "lookleft",
  "payload": {},
  "hmac": "<sha256 hex>"
}
```

Signature input is canonical JSON of:

```json
{
  "cmd": "lookleft",
  "payload": {},
  "seq": 1,
  "session_id": "12",
  "ts": 1735689600000
}
```

using HMAC-SHA256 with `CONTROL_HMAC_SECRET`.

### Robot

- `POST /api/robot/emotion`
- `POST /api/robot/command`
- `GET /api/robot/command`
- `GET /api/robot/emotion/current`
- `GET /api/robot/status`
- `WS /api/robot/live`

### Stream

- `GET /api/stream/robot`
- `GET /api/stream/robot-audio`
- `GET /api/stream/robot-snapshot`
- `GET /api/stream/camera/capabilities`
- `GET /api/stream/source`
- `POST /api/stream/source/resolve`


### Stream Source Modes

- `STREAM_SOURCE_MODE=proxy`
  - existing behavior
  - backend proxies `STREAM_SOURCE_URL`, audio, snapshot, and optional PTZ endpoints
- `STREAM_SOURCE_MODE=usb`
  - backend captures directly from a USB webcam attached to the backend host
  - set `USB_CAMERA_INDEX` to the external webcam device number, typically `1` when the laptop camera is `0`
  - stream endpoint serves MJPEG from the local camera
  - snapshot endpoint serves a JPEG from the local camera
  - audio and PTZ endpoints are unavailable in USB mode

For your setup, use the external webcam for backend video paths with:

```env
STREAM_SOURCE_MODE=usb
USB_CAMERA_INDEX=1
```

Login, register, and the local emotion camera use the browser webcam path. On Mac platforms the default camera selection now prefers the MacBook built-in camera when it is available.

For admin access after a clean slate:

- Register the first account
- Log in with that account and complete face verification
- Any later username remains a regular user

## Troubleshooting

- `address already in use` on `8000`, `3000`, or `5173`: an older backend/frontend/dev-server process is already running. Clear the port, then start the app again.
- Backend ignores root `.env`: FastAPI loads `backend/.env`.
- Frontend points to the wrong API host: check `frontend/.env.local`.
- `.local/` contains machine-local runtime files for the local Postgres setup and should not be committed.

## ESP32 Integration

Two delivery modes are supported:

### 1. Websocket push

ESP32 can connect to:

```text
ws://<backend-host>:8000/api/robot/live?robot_id=robot-1&token=<ROBOT_WS_TOKEN>
```

### 2. Polling fallback

ESP32 can poll:

```text
GET /api/robot/command?robot_id=robot-1&token=<ROBOT_WS_TOKEN>&last_seen_id=<previous-command-id>
```

Example response when a new command is available:

```json
{
  "pending": true,
  "command": {
    "command_id": "cmd-1735689600000-a1b2c3d4",
    "robot_id": "robot-1",
    "command": "happy",
    "source": "emotion_api",
    "issued_at": 1735689600000
  }
}
```

Example response when there is no new command:

```json
{
  "pending": false,
  "command": null
}
```

The ESP32 should store the last `command_id` and send it back as `last_seen_id` to avoid duplicate execution.

Supported eye commands:

- `happy`
- `sad`
- `angry`
- `surprised`
- `neutral`
- `lookleft`
- `lookright`
- `center`

## Notes

- `.env.example` now uses placeholders only
- `.gitignore` excludes generated assets and local secrets
- `frontend/.next` and other generated files should not be committed
