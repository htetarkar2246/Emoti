import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text

from app import models as _models  # Ensure all model tables are registered before bootstrap.
from app.api import admin, auth, control, dashboard, robot, stream
from app.api.middleware import SecurityAuditMiddleware
from app.core.config import settings
from app.db.session import engine
from app.services.cache import redis_client
from app.services.schema_bootstrap import bootstrap_schema, missing_required_tables

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

try:
    SCHEMA_BOOTSTRAP = bootstrap_schema(engine)
except Exception:
    logger.exception("Database schema bootstrap failed during startup")
    raise

app = FastAPI(title="Emoti API", version="0.1.0")
cors_config = {
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
}
if settings.ENVIRONMENT == "dev":
    cors_config["allow_origin_regex"] = r"^https?://.*$"
else:
    cors_config["allow_origins"] = settings.CORS_ORIGINS
app.add_middleware(CORSMiddleware, **cors_config)
app.add_middleware(SecurityAuditMiddleware)

for router in (auth.router, admin.router, dashboard.router, control.router, stream.router, robot.router):
    app.include_router(router)
    app.include_router(router, prefix="/api")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": exc.errors(), "message": "Validation failed"})


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "message": "Request failed"})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/ready")
async def readiness():
    checks = {"database": "ok", "redis": "ok"}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        missing_tables = missing_required_tables(engine)
        if missing_tables:
            checks["database"] = {
                "status": "down",
                "missing_tables": missing_tables,
            }
    except Exception:
        checks["database"] = "down"

    try:
        await redis_client.ping()
    except Exception:
        checks["redis"] = "down"

    overall = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return {"status": overall, "checks": checks}


@app.get("/ready")
async def ready():
    return await readiness()


@app.get("/api/health")
def api_health():
    return health()


@app.get("/api/ready")
async def api_ready():
    return await readiness()
