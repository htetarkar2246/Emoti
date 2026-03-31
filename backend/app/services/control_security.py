import hashlib
import hmac
import json
import time

from app.core.config import settings


def canonical_packet_payload(packet: dict) -> dict:
    return {
        "session_id": packet.get("session_id"),
        "seq": packet.get("seq"),
        "ts": packet.get("ts"),
        "cmd": packet.get("cmd"),
        "payload": packet.get("payload"),
    }


def canonical_json(data: dict) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def validate_packet_signature(packet: dict) -> bool:
    provided = packet.get("hmac", "")
    signing_data = canonical_packet_payload(packet)
    encoded = canonical_json(signing_data).encode("utf-8")
    expected = hmac.new(settings.CONTROL_HMAC_SECRET.encode("utf-8"), encoded, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided, expected)


def validate_timestamp(ts_ms: int, tolerance_ms: int = 3000) -> bool:
    now_ms = int(time.time() * 1000)
    return abs(now_ms - ts_ms) <= tolerance_ms
