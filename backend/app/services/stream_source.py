from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlparse

from app.core.config import settings

_STATE_PATH = Path(__file__).resolve().parents[2] / ".stream_runtime_source.json"
_LOCK = threading.Lock()


@dataclass
class StreamSourceState:
    source_url: str
    audio_url: str
    snapshot_url: str
    username: str
    password: str


def _derive_audio_url(source_url: str) -> str:
    return source_url.replace("/video", "/audio.wav")


def _derive_snapshot_url(source_url: str) -> str:
    return source_url.replace("/video", "/shot.jpg")


def _default_state() -> StreamSourceState:
    source_url = settings.STREAM_SOURCE_URL
    return StreamSourceState(
        source_url=source_url,
        audio_url=settings.STREAM_AUDIO_SOURCE_URL or _derive_audio_url(source_url),
        snapshot_url=settings.STREAM_SNAPSHOT_SOURCE_URL or _derive_snapshot_url(source_url),
        username=settings.STREAM_SOURCE_USERNAME,
        password=settings.STREAM_SOURCE_PASSWORD,
    )


def load_stream_source_state() -> StreamSourceState:
    with _LOCK:
        if not _STATE_PATH.exists():
            return _default_state()
        try:
            raw = json.loads(_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return _default_state()
        base = _default_state()
        return StreamSourceState(
            source_url=str(raw.get("source_url") or base.source_url),
            audio_url=str(raw.get("audio_url") or base.audio_url),
            snapshot_url=str(raw.get("snapshot_url") or base.snapshot_url),
            username=str(raw.get("username") or base.username),
            password=str(raw.get("password") or base.password),
        )


def save_stream_source_state(state: StreamSourceState) -> StreamSourceState:
    with _LOCK:
        _STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _STATE_PATH.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")
        return state


def build_state_from_source_url(source_url: str, username: str | None = None, password: str | None = None) -> StreamSourceState:
    source = source_url.strip()
    return StreamSourceState(
        source_url=source,
        audio_url=_derive_audio_url(source),
        snapshot_url=_derive_snapshot_url(source),
        username=settings.STREAM_SOURCE_USERNAME if username is None else username,
        password=settings.STREAM_SOURCE_PASSWORD if password is None else password,
    )


def update_stream_source_state(
    *,
    source_url: str | None = None,
    audio_url: str | None = None,
    snapshot_url: str | None = None,
    username: str | None = None,
    password: str | None = None,
) -> StreamSourceState:
    current = load_stream_source_state()
    next_state = StreamSourceState(
        source_url=(source_url or current.source_url).strip(),
        audio_url=(audio_url or current.audio_url).strip(),
        snapshot_url=(snapshot_url or current.snapshot_url).strip(),
        username=current.username if username is None else username,
        password=current.password if password is None else password,
    )
    return save_stream_source_state(next_state)


def set_stream_source_host(host: str, *, port: int = 8080, scheme: str = "http") -> StreamSourceState:
    clean_host = host.strip()
    if not clean_host:
        raise ValueError("host is required")
    if "://" in clean_host:
        parsed = urlparse(clean_host)
        host_part = parsed.hostname or clean_host
    else:
        host_part = clean_host
    source = f"{scheme}://{host_part}:{port}/video"
    return save_stream_source_state(build_state_from_source_url(source))


def candidate_source_urls() -> list[str]:
    values: list[str] = []
    configured = [part.strip() for part in settings.STREAM_SOURCE_URLS.split(",") if part.strip()]
    values.extend(configured)
    if settings.STREAM_SOURCE_URL:
        values.append(settings.STREAM_SOURCE_URL)
    runtime = load_stream_source_state()
    if runtime.source_url:
        values.append(runtime.source_url)

    unique: list[str] = []
    seen = set()
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    return unique
