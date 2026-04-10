import asyncio
import base64
from dataclasses import dataclass
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from jose import JWTError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import ipaddress
import socket
import ssl
from pathlib import Path
from urllib.parse import urlparse
import websockets

from app.db.session import get_db
from app.core.config import settings
from app.models.models import User
from app.services.security import create_token, decode_token
from app.services.stream_source import (
    StreamSourceState,
    build_state_from_source_url,
    candidate_source_urls,
    load_stream_source_state,
    save_stream_source_state,
    set_stream_source_host,
    update_stream_source_state,
)
from app.services.usb_camera import usb_camera_service

router = APIRouter(prefix="/stream", tags=["stream"])


@dataclass
class _TalkbackWsState:
    websocket: websockets.ClientConnection
    target_url: str
    sample_rate: int


_talkback_ws_lock = asyncio.Lock()
_talkback_ws_state: _TalkbackWsState | None = None


def _is_usb_mode() -> bool:
    return settings.STREAM_SOURCE_MODE.strip().lower() == "usb"


def _usb_source_descriptor() -> str:
    return f"usb://camera/{settings.USB_CAMERA_INDEX}"


def _ensure_usb_camera_running() -> None:
    usb_camera_service.ensure_running(
        camera_index=settings.USB_CAMERA_INDEX,
        width=settings.USB_CAMERA_WIDTH,
        height=settings.USB_CAMERA_HEIGHT,
        fps=settings.USB_CAMERA_FPS,
    )


def _is_private_source_allowed(source_url: str) -> bool:
    parsed = urlparse(source_url)
    host = parsed.hostname
    if not host:
        return False

    try:
        nets = [net.strip() for net in settings.STREAM_ALLOWED_SOURCE_NETS.split(",") if net.strip()]
        allowed_nets = [ipaddress.ip_network(net) for net in nets]
    except ValueError:
        return False

    candidate_ips: list[ipaddress._BaseAddress] = []
    try:
        candidate_ips.append(ipaddress.ip_address(host))
    except ValueError:
        try:
            for info in socket.getaddrinfo(host, None):
                ip_raw = info[4][0]
                candidate_ips.append(ipaddress.ip_address(ip_raw))
        except OSError:
            return False

    if not candidate_ips:
        return False
    return all(any(ip in net for net in allowed_nets) for ip in candidate_ips)


def _audio_source_url() -> str:
    return load_stream_source_state().audio_url


def _snapshot_source_url() -> str:
    return load_stream_source_state().snapshot_url


def _talk_target_url() -> str:
    return settings.STREAM_TALK_TARGET_URL.strip()


def _upstream_headers(state: StreamSourceState | None = None) -> dict[str, str]:
    headers = {"Connection": "close"}
    return headers


def _upstream_basic_headers(state: StreamSourceState | None = None) -> dict[str, str]:
    headers = _upstream_headers(state)
    source = state or load_stream_source_state()
    username = (source.username or "").strip()
    password = source.password or ""
    if not username:
        return headers
    token = f"{username}:{password}".encode("utf-8")
    encoded = base64.b64encode(token).decode("ascii")
    headers["Authorization"] = f"Basic {encoded}"
    return headers


def _upstream_auth(state: StreamSourceState | None = None) -> httpx.Auth | None:
    source = state or load_stream_source_state()
    username = (source.username or "").strip()
    password = source.password or ""
    if not username:
        return None
    return httpx.DigestAuth(username, password)


def _verify_config() -> bool | str:
    verify: bool | str = settings.STREAM_SOURCE_VERIFY_TLS
    if settings.STREAM_SOURCE_CA_CERT_PATH:
        ca_path = Path(settings.STREAM_SOURCE_CA_CERT_PATH)
        if not ca_path.exists():
            raise HTTPException(status_code=500, detail="STREAM_SOURCE_CA_CERT_PATH not found")
        verify = str(ca_path)
    return verify


def _build_ws_ssl_context(verify: bool | str):
    if verify is False:
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        return ssl_ctx
    if isinstance(verify, str):
        return ssl.create_default_context(cafile=verify)
    return ssl.create_default_context()


def _wav_stream_header(sample_rate: int) -> bytes:
    header = bytearray(44)
    header[0:4] = b"RIFF"
    header[4:8] = (0xFFFFFFFF).to_bytes(4, "little")
    header[8:12] = b"WAVE"
    header[12:16] = b"fmt "
    header[16:20] = (16).to_bytes(4, "little")
    header[20:22] = (1).to_bytes(2, "little")
    header[22:24] = (1).to_bytes(2, "little")
    header[24:28] = sample_rate.to_bytes(4, "little")
    header[28:32] = (sample_rate * 2).to_bytes(4, "little")
    header[32:34] = (2).to_bytes(2, "little")
    header[34:36] = (16).to_bytes(2, "little")
    header[36:40] = b"data"
    header[40:44] = (0xFFFFFFFF).to_bytes(4, "little")
    return bytes(header)


def _split_wav_payload(payload: bytes) -> tuple[int, bytes]:
    if len(payload) < 44 or payload[0:4] != b"RIFF" or payload[8:12] != b"WAVE":
        raise HTTPException(status_code=400, detail="Talkback payload must be a WAV stream")
    sample_rate = int.from_bytes(payload[24:28], "little", signed=False)
    pcm = payload[44:]
    if sample_rate <= 0:
        raise HTTPException(status_code=400, detail="Talkback WAV sample rate is invalid")
    if not pcm:
        raise HTTPException(status_code=400, detail="Talkback WAV payload is empty")
    return sample_rate, pcm


async def _send_ws_talkback_chunk(
    target_url: str,
    headers: dict[str, str],
    verify: bool | str,
    payload: bytes,
) -> None:
    global _talkback_ws_state

    sample_rate, pcm = _split_wav_payload(payload)
    async with _talkback_ws_lock:
        state = _talkback_ws_state
        should_reconnect = (
            state is None
            or state.target_url != target_url
            or state.sample_rate != sample_rate
            or state.websocket.state != 1
        )
        if should_reconnect:
            if state is not None:
                try:
                    await state.websocket.close()
                except Exception:
                    pass
            ssl_ctx = _build_ws_ssl_context(verify) if target_url.startswith("wss://") else None
            try:
                websocket = await websockets.connect(
                    target_url,
                    additional_headers=headers,
                    open_timeout=4.0,
                    close_timeout=2.0,
                    max_size=None,
                    ssl=ssl_ctx,
                )
                await websocket.send(_wav_stream_header(sample_rate))
            except Exception as exc:
                detail = f"Unable to reach robot talk target: {exc.__class__.__name__}"
                message = str(exc).strip()
                if message:
                    detail = f"{detail}: {message}"
                raise HTTPException(status_code=502, detail=detail) from exc
            _talkback_ws_state = _TalkbackWsState(
                websocket=websocket,
                target_url=target_url,
                sample_rate=sample_rate,
            )

        try:
            await _talkback_ws_state.websocket.send(pcm)
        except Exception as exc:
            try:
                await _talkback_ws_state.websocket.close()
            except Exception:
                pass
            _talkback_ws_state = None
            detail = f"Unable to reach robot talk target: {exc.__class__.__name__}"
            message = str(exc).strip()
            if message:
                detail = f"{detail}: {message}"
            raise HTTPException(status_code=502, detail=detail) from exc


def _ensure_private_source_or_fail(source_url: str, source_name: str):
    if settings.STREAM_ENFORCE_PRIVATE_SOURCE and not _is_private_source_allowed(source_url):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{source_name} host is not allowed")


class CameraMovePayload(BaseModel):
    x: int = Field(..., ge=-100, le=100, description="Horizontal movement delta")
    y: int = Field(..., ge=-100, le=100, description="Vertical movement delta")


class CameraZoomPayload(BaseModel):
    action: str = Field(..., description="in, out, or set")
    level: int | None = Field(default=None, ge=0, le=100, description="Zoom level used for set action")


class StreamSourcePayload(BaseModel):
    host: str | None = None
    port: int = Field(default=8080, ge=1, le=65535)
    scheme: str = Field(default="http")
    source_url: str | None = None
    audio_url: str | None = None
    snapshot_url: str | None = None
    username: str | None = None
    password: str | None = None


async def _probe_source_url(url: str, state: StreamSourceState) -> bool:
    _ensure_private_source_or_fail(url, "STREAM_SOURCE_URL")
    verify = _verify_config()
    headers = _upstream_headers(state)
    auth = _upstream_auth(state)
    timeout = httpx.Timeout(connect=3.0, read=3.0, write=4.0, pool=3.0)
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        verify=verify,
        trust_env=False,
        auth=auth,
    ) as client:
        try:
            req = client.build_request("GET", url, headers=headers)
            resp = await client.send(req, stream=True)
        except httpx.HTTPError:
            return False
        ok = resp.status_code == 200
        await resp.aclose()
        return ok


async def _resolve_active_stream_state() -> StreamSourceState:
    runtime_state = load_stream_source_state()
    if await _probe_source_url(runtime_state.source_url, runtime_state):
        return runtime_state

    tried_keys: set[tuple[str, str, str]] = set()
    for url in candidate_source_urls():
        for username, password in (
            (settings.STREAM_SOURCE_USERNAME, settings.STREAM_SOURCE_PASSWORD),
            (runtime_state.username, runtime_state.password),
        ):
            key = (url, username or "", password or "")
            if key in tried_keys:
                continue
            tried_keys.add(key)
            candidate_state = build_state_from_source_url(url, username=username, password=password)
            if await _probe_source_url(candidate_state.source_url, candidate_state):
                save_stream_source_state(candidate_state)
                return candidate_state
    raise HTTPException(status_code=502, detail="Unable to reach any configured stream source URL")

async def _open_upstream(client: httpx.AsyncClient, url: str, headers: dict[str, str], label: str):
    def _http_fallback_url(candidate: str) -> str | None:
        parsed = urlparse(candidate)
        if parsed.scheme.lower() != "https":
            return None
        if not settings.STREAM_SOURCE_AUTO_FALLBACK_HTTP:
            return None
        # Only allow auto-downgrade for private/local source hosts.
        if settings.STREAM_ENFORCE_PRIVATE_SOURCE and not _is_private_source_allowed(candidate):
            return None
        return parsed._replace(scheme="http").geturl()

    try:
        return await client.send(client.build_request("GET", url, headers=headers), stream=True)
    except httpx.HTTPError as exc:
        fallback = _http_fallback_url(url)
        if fallback:
            try:
                return await client.send(client.build_request("GET", fallback, headers=headers), stream=True)
            except httpx.HTTPError:
                pass
        await client.aclose()
        detail = f"Unable to reach {label}: {exc.__class__.__name__}"
        message = str(exc).strip()
        if message:
            detail = f"{detail}: {message}"
        raise HTTPException(status_code=502, detail=detail) from exc


def _resolve_user(
    request: Request, db: Session, access_token: str | None, stream_token: str | None
) -> User:
    # Stream auth is disabled in current local workflow.
    user = db.query(User).order_by(User.id.asc()).first()
    if user:
        return user
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No users found")

    if stream_token:
        try:
            payload = decode_token(stream_token)
        except JWTError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid stream token") from exc
        if payload.get("type") != "stream":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid stream token type")
        username = payload.get("sub")
        user = db.query(User).filter(User.username == username).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
        return user

    auth_header = request.headers.get("authorization", "")
    bearer_token = ""
    if auth_header.lower().startswith("bearer "):
        bearer_token = auth_header[7:].strip()

    query_access_token = (access_token or "").strip()
    if settings.STREAM_DISABLE_ACCESS_TOKEN_QUERY and query_access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="access_token query auth is disabled; use bearer header or stream token",
        )

    token = bearer_token or query_access_token
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")

    try:
        payload = decode_token(token)
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc

    if payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    username = payload.get("sub")
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def _resolve_user_from_refresh_token(refresh_token: str, db: Session) -> User:
    try:
        payload = decode_token(refresh_token)
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from exc

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token type")

    username = payload.get("sub")
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def _resolve_dev_fallback_user(db: Session) -> User:
    user = db.query(User).order_by(User.id.asc()).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No users available for dev fallback")
    return user


@router.get("/token")
def create_stream_ticket(
    request: Request,
    db: Session = Depends(get_db),
    access_token: str | None = None,
    x_refresh_token: str | None = Header(default=None, alias="X-Refresh-Token"),
):
    # Stream endpoints are intentionally public in current local workflow.
    token = create_token("public-stream", minutes=10, token_type="stream")
    return {"stream_token": token}


@router.get("/robot")
async def robot_stream(
    request: Request,
    access_token: str | None = None,
    stream_token: str | None = None,
    db: Session = Depends(get_db),
):
    if _is_usb_mode():
        _ensure_usb_camera_running()
        try:
            first_frame = usb_camera_service.get_frame(timeout_seconds=5.0)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        async def iter_usb_stream():
            last_seq = first_frame.seq
            header = (
                b"--frame\r\n"
                + f"Content-Type: {first_frame.content_type}\r\n".encode("ascii")
                + f"Content-Length: {len(first_frame.payload)}\r\n\r\n".encode("ascii")
            )
            yield header + first_frame.payload + b"\r\n"
            while True:
                frame = usb_camera_service.get_frame(timeout_seconds=5.0)

                if frame.seq != last_seq:
                    last_seq = frame.seq
                    header = (
                        b"--frame\r\n"
                        + f"Content-Type: {frame.content_type}\r\n".encode("ascii")
                        + f"Content-Length: {len(frame.payload)}\r\n\r\n".encode("ascii")
                    )
                    yield header + frame.payload + b"\r\n"
                await asyncio.sleep(0.04)

        return StreamingResponse(
            iter_usb_stream(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    state = await _resolve_active_stream_state()
    source_url = state.source_url
    _ensure_private_source_or_fail(source_url, "STREAM_SOURCE_URL")
    verify = _verify_config()
    auth = _upstream_auth(state)

    headers = _upstream_headers(state)
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(connect=5.0, read=None, write=10.0, pool=5.0),
        follow_redirects=True,
        verify=verify,
        trust_env=False,
        auth=auth,
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=0),
    )
    upstream = await _open_upstream(client, source_url, headers, "robot stream")
    if upstream.status_code != 200:
        upstream_status = upstream.status_code
        upstream_ct = upstream.headers.get("content-type", "")
        body_snippet = ""
        try:
            raw = await upstream.aread()
            if raw:
                body_snippet = raw[:200].decode("utf-8", errors="replace")
        except Exception:
            body_snippet = ""
        await upstream.aclose()
        await client.aclose()
        detail = f"Upstream robot stream returned HTTP {upstream_status}"
        if upstream_ct:
            detail += f" ({upstream_ct})"
        if body_snippet:
            detail += f": {body_snippet}"
        raise HTTPException(status_code=502, detail=detail)

    content_type = upstream.headers.get("content-type", "multipart/x-mixed-replace")

    async def iter_stream():
        try:
            async for chunk in upstream.aiter_bytes():
                if chunk:
                    yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        iter_stream(),
        media_type=content_type,
        headers={
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/robot-audio")
async def robot_audio_stream(
    request: Request,
    access_token: str | None = None,
    stream_token: str | None = None,
    db: Session = Depends(get_db),
):
    if _is_usb_mode():
        raise HTTPException(status_code=501, detail="USB camera mode does not provide audio streaming")

    state = await _resolve_active_stream_state()
    audio_url = state.audio_url
    _ensure_private_source_or_fail(audio_url, "STREAM_AUDIO_SOURCE_URL")
    verify = _verify_config()
    auth = _upstream_auth(state)

    headers = _upstream_headers(state)
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(connect=5.0, read=None, write=10.0, pool=5.0),
        follow_redirects=True,
        verify=verify,
        trust_env=False,
        auth=auth,
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=0),
    )
    upstream = await _open_upstream(client, audio_url, headers, "robot audio stream")
    if upstream.status_code != 200:
        upstream_status = upstream.status_code
        upstream_ct = upstream.headers.get("content-type", "")
        body_snippet = ""
        try:
            raw = await upstream.aread()
            if raw:
                body_snippet = raw[:200].decode("utf-8", errors="replace")
        except Exception:
            body_snippet = ""
        await upstream.aclose()
        await client.aclose()
        detail = f"Upstream robot audio stream returned HTTP {upstream_status}"
        if upstream_ct:
            detail += f" ({upstream_ct})"
        if body_snippet:
            detail += f": {body_snippet}"
        raise HTTPException(status_code=502, detail=detail)

    content_type = upstream.headers.get("content-type", "audio/wav")

    async def iter_stream():
        try:
            async for chunk in upstream.aiter_bytes():
                if chunk:
                    yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        iter_stream(),
        media_type=content_type,
        headers={
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/robot-talk")
async def robot_talk_upload(
    request: Request,
    access_token: str | None = None,
    stream_token: str | None = None,
    db: Session = Depends(get_db),
):
    target_url = _talk_target_url()
    if not target_url:
        raise HTTPException(status_code=501, detail="STREAM_TALK_TARGET_URL is not configured")
    _ensure_private_source_or_fail(target_url, "STREAM_TALK_TARGET_URL")

    payload = await request.body()
    if not payload:
        raise HTTPException(status_code=400, detail="No audio payload received")

    headers = _upstream_basic_headers()
    content_type = request.headers.get("content-type", "").strip()
    headers["Content-Type"] = content_type or "application/octet-stream"

    parsed_target = urlparse(target_url)
    scheme = parsed_target.scheme.lower()
    if scheme in {"ws", "wss"}:
        verify = _verify_config()
        await _send_ws_talkback_chunk(target_url, headers, verify, payload)
        return {"ok": True, "bytes_sent": len(payload), "upstream_status": 101}

    method = settings.STREAM_TALK_METHOD.strip().upper() or "POST"
    if method not in {"POST", "PUT"}:
        raise HTTPException(status_code=500, detail="STREAM_TALK_METHOD must be POST or PUT")

    verify = _verify_config()
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(connect=4.0, read=10.0, write=10.0, pool=5.0),
        follow_redirects=True,
        verify=verify,
        trust_env=False,
        limits=httpx.Limits(max_connections=20, max_keepalive_connections=0),
    )
    try:
        upstream = await client.request(
            method,
            target_url,
            headers=headers,
            content=payload,
            auth=_upstream_auth(),
        )
    except httpx.HTTPError as exc:
        await client.aclose()
        detail = f"Unable to reach robot talk target: {exc.__class__.__name__}"
        message = str(exc).strip()
        if message:
            detail = f"{detail}: {message}"
        raise HTTPException(status_code=502, detail=detail) from exc

    if upstream.status_code >= 400:
        body_snippet = ""
        try:
            raw = upstream.content
            if raw:
                body_snippet = raw[:200].decode("utf-8", errors="replace")
        except Exception:
            body_snippet = ""
        await client.aclose()
        detail = f"Upstream robot talk target returned HTTP {upstream.status_code}"
        upstream_ct = upstream.headers.get("content-type", "")
        if upstream_ct:
            detail += f" ({upstream_ct})"
        if body_snippet:
            detail += f": {body_snippet}"
        raise HTTPException(status_code=502, detail=detail)

    await client.aclose()
    return {"ok": True, "bytes_sent": len(payload), "upstream_status": upstream.status_code}


@router.get("/robot-snapshot")
async def robot_snapshot(
    request: Request,
    access_token: str | None = None,
    stream_token: str | None = None,
    db: Session = Depends(get_db),
):
    if _is_usb_mode():
        _ensure_usb_camera_running()
        try:
            frame = usb_camera_service.get_frame(timeout_seconds=5.0)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return StreamingResponse(
            iter([frame.payload]),
            media_type=frame.content_type,
            headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
        )

    state = await _resolve_active_stream_state()
    snapshot_url = state.snapshot_url
    _ensure_private_source_or_fail(snapshot_url, "STREAM_SNAPSHOT_SOURCE_URL")

    headers = _upstream_headers(state)
    auth = _upstream_auth(state)
    verify = _verify_config()
    timeout = httpx.Timeout(connect=4.0, read=10.0, write=10.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, verify=verify, trust_env=False) as client:
        try:
            upstream = await client.get(snapshot_url, headers=headers, auth=auth)
        except httpx.HTTPError as exc:
            detail = f"Unable to reach robot snapshot: {exc.__class__.__name__}"
            message = str(exc).strip()
            if message:
                detail = f"{detail}: {message}"
            raise HTTPException(status_code=502, detail=detail) from exc

        if upstream.status_code != 200:
            detail = f"Upstream robot snapshot returned HTTP {upstream.status_code}"
            upstream_ct = upstream.headers.get("content-type", "")
            if upstream_ct:
                detail += f" ({upstream_ct})"
            snippet = upstream.text[:200].strip() if upstream.text else ""
            if snippet:
                detail += f": {snippet}"
            raise HTTPException(status_code=502, detail=detail)

        content_type = upstream.headers.get("content-type", "image/jpeg")
        return StreamingResponse(
            iter([upstream.content]),
            media_type=content_type,
            headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
        )


def _apply_template_url(template: str, **values: int) -> str:
    try:
        return template.format(**values)
    except KeyError as exc:
        missing = exc.args[0] if exc.args else "unknown"
        raise HTTPException(status_code=500, detail=f"Missing placeholder '{missing}' in template") from exc


async def _fire_camera_command(url: str, label: str):
    _ensure_private_source_or_fail(url, label)
    headers = _upstream_headers()
    auth = _upstream_auth()
    verify = _verify_config()
    timeout = httpx.Timeout(connect=4.0, read=8.0, write=8.0, pool=4.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, verify=verify, trust_env=False) as client:
        try:
            resp = await client.get(url, headers=headers, auth=auth)
        except httpx.HTTPError as exc:
            detail = f"Unable to reach {label}: {exc.__class__.__name__}"
            message = str(exc).strip()
            if message:
                detail = f"{detail}: {message}"
            raise HTTPException(status_code=502, detail=detail) from exc
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"{label} returned HTTP {resp.status_code}")
    return {"ok": True, "upstream_status": resp.status_code}


@router.get("/camera/capabilities")
def camera_capabilities():
    if _is_usb_mode():
        return {
            "snapshot": True,
            "move": False,
            "zoom_in": False,
            "zoom_out": False,
            "zoom_set": False,
        }
    return {
        "snapshot": bool(_snapshot_source_url()),
        "move": bool(settings.STREAM_PTZ_MOVE_URL_TEMPLATE.strip()),
        "zoom_in": bool(settings.STREAM_ZOOM_IN_URL.strip()),
        "zoom_out": bool(settings.STREAM_ZOOM_OUT_URL.strip()),
        "zoom_set": bool(settings.STREAM_ZOOM_SET_URL_TEMPLATE.strip()),
    }


@router.get("/source")
def get_stream_source():
    if _is_usb_mode():
        status = usb_camera_service.status()
        return {
            "mode": "usb",
            "source_url": _usb_source_descriptor(),
            "audio_url": "",
            "snapshot_url": _usb_source_descriptor(),
            "username": "",
            "has_password": False,
            "candidates": [],
            "usb_camera_index": settings.USB_CAMERA_INDEX,
            "usb_camera_width": settings.USB_CAMERA_WIDTH,
            "usb_camera_height": settings.USB_CAMERA_HEIGHT,
            "usb_camera_fps": settings.USB_CAMERA_FPS,
            "usb_status": status,
        }
    state = load_stream_source_state()
    return {
        "mode": "proxy",
        "source_url": state.source_url,
        "audio_url": state.audio_url,
        "snapshot_url": state.snapshot_url,
        "username": state.username,
        "has_password": bool(state.password),
        "candidates": candidate_source_urls(),
    }


@router.put("/source")
def update_stream_source(payload: StreamSourcePayload):
    if payload.host:
        state = set_stream_source_host(payload.host, port=payload.port, scheme=payload.scheme.strip() or "http")
        return {
            "ok": True,
            "source_url": state.source_url,
            "audio_url": state.audio_url,
            "snapshot_url": state.snapshot_url,
            "username": state.username,
            "has_password": bool(state.password),
        }

    state = update_stream_source_state(
        source_url=payload.source_url,
        audio_url=payload.audio_url,
        snapshot_url=payload.snapshot_url,
        username=payload.username,
        password=payload.password,
    )
    return {
        "ok": True,
        "source_url": state.source_url,
        "audio_url": state.audio_url,
        "snapshot_url": state.snapshot_url,
        "username": state.username,
        "has_password": bool(state.password),
    }


@router.post("/source/resolve")
async def resolve_stream_source():
    if _is_usb_mode():
        _ensure_usb_camera_running()
        return {
            "ok": True,
            "mode": "usb",
            "source_url": _usb_source_descriptor(),
            "audio_url": "",
            "snapshot_url": _usb_source_descriptor(),
            "username": "",
            "has_password": False,
            "usb_camera_index": settings.USB_CAMERA_INDEX,
        }
    state = await _resolve_active_stream_state()
    return {
        "ok": True,
        "mode": "proxy",
        "source_url": state.source_url,
        "audio_url": state.audio_url,
        "snapshot_url": state.snapshot_url,
        "username": state.username,
        "has_password": bool(state.password),
    }


@router.post("/camera/move")
async def camera_move(
    payload: CameraMovePayload,
    request: Request,
    access_token: str | None = None,
    stream_token: str | None = None,
    db: Session = Depends(get_db),
):
    if _is_usb_mode():
        raise HTTPException(status_code=501, detail="USB camera mode does not support PTZ move")
    template = settings.STREAM_PTZ_MOVE_URL_TEMPLATE.strip()
    if not template:
        raise HTTPException(status_code=501, detail="STREAM_PTZ_MOVE_URL_TEMPLATE is not configured")
    target_url = _apply_template_url(template, x=payload.x, y=payload.y)
    result = await _fire_camera_command(target_url, "camera move command")
    return {**result, "x": payload.x, "y": payload.y}


@router.post("/camera/zoom")
async def camera_zoom(
    payload: CameraZoomPayload,
    request: Request,
    access_token: str | None = None,
    stream_token: str | None = None,
    db: Session = Depends(get_db),
):
    if _is_usb_mode():
        raise HTTPException(status_code=501, detail="USB camera mode does not support PTZ zoom")
    action = payload.action.strip().lower()
    if action == "in":
        target_url = settings.STREAM_ZOOM_IN_URL.strip()
        if not target_url:
            raise HTTPException(status_code=501, detail="STREAM_ZOOM_IN_URL is not configured")
    elif action == "out":
        target_url = settings.STREAM_ZOOM_OUT_URL.strip()
        if not target_url:
            raise HTTPException(status_code=501, detail="STREAM_ZOOM_OUT_URL is not configured")
    elif action == "set":
        template = settings.STREAM_ZOOM_SET_URL_TEMPLATE.strip()
        if not template:
            raise HTTPException(status_code=501, detail="STREAM_ZOOM_SET_URL_TEMPLATE is not configured")
        if payload.level is None:
            raise HTTPException(status_code=400, detail="level is required when action is 'set'")
        target_url = _apply_template_url(template, level=payload.level)
    else:
        raise HTTPException(status_code=400, detail="action must be one of: in, out, set")

    result = await _fire_camera_command(target_url, f"camera zoom '{action}' command")
    return {**result, "action": action, "level": payload.level}
