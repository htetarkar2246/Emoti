import base64
import socket
from urllib.parse import urlparse

import httpx

from app.core.config import settings


def _auth_headers() -> dict[str, str]:
    user = settings.STREAM_SOURCE_USERNAME.strip()
    if not user:
        return {}
    token = base64.b64encode(f"{user}:{settings.STREAM_SOURCE_PASSWORD}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}"}


def main() -> int:
    video = settings.STREAM_SOURCE_URL
    audio = settings.STREAM_AUDIO_SOURCE_URL or video.replace("/video", "/audio.wav")
    snapshot = settings.STREAM_SNAPSHOT_SOURCE_URL or video.replace("/video", "/shot.jpg")
    print(f"video={video}")
    print(f"audio={audio}")
    print(f"snapshot={snapshot}")
    print(f"user={settings.STREAM_SOURCE_USERNAME}")

    host = urlparse(video).hostname
    port = urlparse(video).port or 80
    if host:
        s = socket.socket()
        s.settimeout(4)
        try:
            s.connect((host, port))
            print(f"tcp={host}:{port} ok")
        except Exception as exc:
            print(f"tcp={host}:{port} fail {exc.__class__.__name__}: {exc}")
        finally:
            s.close()

    headers = _auth_headers()
    with httpx.Client(timeout=8, verify=settings.STREAM_SOURCE_VERIFY_TLS, follow_redirects=True, trust_env=False) as c:
        for label, url in [("video", video), ("audio", audio), ("snapshot", snapshot)]:
            try:
                r = c.get(url, headers=headers)
                print(f"{label}: {r.status_code} {r.headers.get('content-type', '')}")
            except Exception as exc:
                print(f"{label}: EXC {exc.__class__.__name__}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
