import logging
import secrets
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.models import ControlSession, User
from app.schemas.control import ControlPacket, ControlSessionStartResponse
from app.services import cache
from app.services.control_security import validate_packet_signature, validate_timestamp
from app.services.control_emotion import infer_emotion

router = APIRouter(prefix="/control", tags=["control"])
last_seq: dict[str, int] = defaultdict(lambda: -1)
logger = logging.getLogger(__name__)


async def _publish_robot_command(robot_id: str, cmd: str, payload: dict) -> None:
    command_map = {
        "lookleft": "lookleft",
        "lookright": "lookright",
        "center": "center",
        "happy": "happy",
        "sad": "sad",
        "angry": "angry",
        "surprised": "surprised",
        "neutral": "neutral",
    }
    command_name = command_map.get(cmd)
    if not command_name:
        return

    command = {
        "command_id": f"cmd-{int(time.time() * 1000)}-{secrets.token_hex(4)}",
        "robot_id": robot_id,
        "command": command_name,
        "source": "control_live",
        "issued_at": int(time.time() * 1000),
        "payload": payload,
    }
    await cache.save_robot_command(robot_id, command)
    logger.info("Queued robot command from control websocket: robot_id=%s command=%s", robot_id, command_name)


@router.post("/session/start", response_model=ControlSessionStartResponse)
async def start_control_session(user: User = Depends(current_user), db: Session = Depends(get_db)):
    session = ControlSession(user_id=user.id, robot_id="robot-1")
    db.add(session)
    db.commit()
    db.refresh(session)
    token = secrets.token_urlsafe(24)
    await cache.store_control_token(session.id, token, settings.CONTROL_TOKEN_TTL_SECONDS)
    logger.info("Started control session: session_id=%s user_id=%s robot_id=%s", session.id, user.id, session.robot_id)
    return ControlSessionStartResponse(session_id=session.id, control_token=token, ttl_seconds=settings.CONTROL_TOKEN_TTL_SECONDS)


@router.websocket("/live")
async def control_live(ws: WebSocket):
    await ws.accept()
    session_key = None
    robot_id = settings.ROBOT_DEFAULT_ID
    try:
        init_message = await ws.receive_json()
        session_id = int(init_message["session_id"])
        control_token = init_message["control_token"]
        if not await cache.is_control_token_valid(session_id, control_token):
            await ws.send_json({"type": "error", "detail": "Invalid control token"})
            await ws.close(code=4401)
            return
        session_key = str(session_id)
        logger.info("Control websocket authenticated: session_id=%s", session_id)
        await ws.send_json({"type": "ready"})
        while True:
            raw_packet = await ws.receive_json()
            try:
                packet_model = ControlPacket.model_validate(raw_packet)
            except ValidationError as exc:
                await ws.send_json({"type": "reject", "reason": "invalid_payload", "detail": exc.errors()})
                continue

            packet = packet_model.model_dump()
            if not validate_packet_signature(packet):
                await ws.send_json({"type": "reject", "reason": "invalid_hmac"})
                logger.warning("Rejected control packet with invalid_hmac: session_id=%s", session_id)
                continue
            if not validate_timestamp(int(packet["ts"])):
                await ws.send_json({"type": "reject", "reason": "stale_timestamp"})
                logger.warning("Rejected stale control packet: session_id=%s seq=%s", session_id, packet["seq"])
                continue
            seq = int(packet["seq"])
            if seq <= last_seq[session_key]:
                await ws.send_json({"type": "reject", "reason": "replay_seq"})
                logger.warning("Rejected replayed control packet: session_id=%s seq=%s", session_id, seq)
                continue
            last_seq[session_key] = seq
            await cache.save_robot_telemetry(
                {"status": "connected", "last_cmd": packet["cmd"], "last_seq": seq, "updated_at": int(time.time())}
            )
            await _publish_robot_command(robot_id, packet["cmd"], packet.get("payload", {}))

            emotion, confidence = infer_emotion(packet.get("payload", {}).get("face_embedding", [0.1] * 16))
            await ws.send_json(
                {
                    "type": "ack",
                    "seq": seq,
                    "telemetry": {"motor_state": packet["cmd"], "signal_rssi": -55, "error_code": 0},
                    "emotion": {"label": emotion, "confidence": confidence},
                }
            )
            logger.info("Accepted control packet: session_id=%s seq=%s cmd=%s", session_id, seq, packet["cmd"])
    except WebSocketDisconnect:
        logger.info("Control websocket disconnected: session_key=%s", session_key)
        return
