import time
import secrets
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect

from app.api.deps import current_user, current_user_optional
from app.core.config import settings
from app.models.models import User
from app.schemas.robot import EmotionCommandRequest, RobotCommandRequest, RobotCommandResponse, RobotEmotionEvent
from app.services.cache import get_robot_command, get_robot_telemetry, save_robot_command, save_robot_telemetry
from app.services.robot_ws import robot_ws_manager

router = APIRouter(prefix="/robot", tags=["robot"])
logger = logging.getLogger(__name__)


@router.get("/status")
async def robot_status(_user: User = Depends(current_user)):
    telemetry = await get_robot_telemetry()
    return {
        "robot_id": settings.ROBOT_DEFAULT_ID,
        "ble_secure": True,
        "encryption": "LE Secure + HMAC payload",
        "telemetry": telemetry,
    }


@router.post("/emotion")
async def set_robot_emotion(req: EmotionCommandRequest, user: User | None = Depends(current_user_optional)):
    if settings.ENVIRONMENT != "dev" and user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    ts = int(time.time() * 1000)
    payload = RobotEmotionEvent(emotion=req.emotion, ts=ts).model_dump()
    telemetry = await get_robot_telemetry()
    telemetry.update({"emotion": req.emotion, "emotion_updated_at": ts})
    await save_robot_telemetry(telemetry)
    await save_robot_command(
        settings.ROBOT_DEFAULT_ID,
        {
            "command_id": f"cmd-{ts}-{secrets.token_hex(4)}",
            "robot_id": settings.ROBOT_DEFAULT_ID,
            "command": req.emotion,
            "source": "emotion_api",
            "issued_at": ts,
        },
    )
    delivered = await robot_ws_manager.broadcast(settings.ROBOT_DEFAULT_ID, payload)
    logger.info("Queued emotion command: robot_id=%s emotion=%s delivered=%s", settings.ROBOT_DEFAULT_ID, req.emotion, delivered)
    return {"ok": True, "sent": req.emotion, "delivered": delivered, "ts": ts}


@router.post("/command")
async def enqueue_robot_command(req: RobotCommandRequest, user: User | None = Depends(current_user_optional)):
    if settings.ENVIRONMENT != "dev" and user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    ts = int(time.time() * 1000)
    command = {
        "command_id": f"cmd-{ts}-{secrets.token_hex(4)}",
        "robot_id": req.robot_id,
        "command": req.command,
        "source": "robot_command_api",
        "issued_at": ts,
    }
    await save_robot_command(req.robot_id, command)
    delivered = await robot_ws_manager.broadcast(req.robot_id, {"type": "command", **command})
    logger.info("Queued robot command: robot_id=%s command=%s delivered=%s", req.robot_id, req.command, delivered)
    return {"ok": True, "delivered": delivered, "command": command}


@router.get("/command", response_model=RobotCommandResponse)
async def get_latest_robot_command(
    robot_id: str = Query(default=settings.ROBOT_DEFAULT_ID),
    token: str = Query(default=""),
    last_seen_id: str = Query(default=""),
):
    if token != settings.ROBOT_WS_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid robot token")

    command = await get_robot_command(robot_id)
    if not command:
        return RobotCommandResponse(pending=False, command=None)
    if last_seen_id and command.get("command_id") == last_seen_id:
        return RobotCommandResponse(pending=False, command=None)
    return RobotCommandResponse(pending=True, command=command)


@router.get("/emotion/current")
async def get_current_robot_emotion():
    telemetry = await get_robot_telemetry()
    return {
        "robot_id": settings.ROBOT_DEFAULT_ID,
        "emotion": telemetry.get("emotion", "neutral"),
        "emotion_updated_at": telemetry.get("emotion_updated_at", 0),
    }


@router.websocket("/live")
async def robot_live(
    ws: WebSocket,
    robot_id: str = Query(default=settings.ROBOT_DEFAULT_ID),
    token: str = Query(default=""),
):
    await ws.accept()
    if token != settings.ROBOT_WS_TOKEN:
        await ws.send_json({"type": "error", "detail": "Invalid robot token"})
        await ws.close(code=4401)
        return

    await robot_ws_manager.register(robot_id, ws)
    await ws.send_json({"type": "ready", "robot_id": robot_id})
    try:
        while True:
            packet = await ws.receive_json()
            if isinstance(packet, dict) and packet.get("type") == "ping":
                await ws.send_json({"type": "pong", "ts": int(time.time() * 1000)})
                await save_robot_telemetry(
                    {
                        "status": "connected",
                        "robot_id": robot_id,
                        "last_seen_at": int(time.time()),
                        "transport": "websocket",
                    }
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await robot_ws_manager.unregister(robot_id, ws)
