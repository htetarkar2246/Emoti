import asyncio
import json
from datetime import datetime

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.db.session import SessionLocal
from app.models.models import SecurityEvent


class SecurityAuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        try:
            response = await call_next(request)
        except asyncio.CancelledError:
            # Browsers can cancel in-flight requests during navigation or reload.
            # Treat that as an expected disconnect instead of surfacing a traceback.
            return Response(status_code=499)
        if (request.url.path.startswith("/auth") or request.url.path.startswith("/api/auth")) and response.status_code >= 400:
            db = SessionLocal()
            try:
                event = SecurityEvent(
                    type="auth_failure",
                    actor_id=None,
                    detail_json=json.dumps(
                        {"path": request.url.path, "status_code": response.status_code, "time": datetime.utcnow().isoformat()}
                    ),
                )
                db.add(event)
                db.commit()
            finally:
                db.close()
        return response
