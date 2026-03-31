import base64
import socket
import urllib.error
import urllib.request


HOST = "192.168.60.183"
PORT = 8080


def main() -> int:
    try:
        with socket.create_connection((HOST, PORT), timeout=3):
            print("tcp-ok")
    except Exception as exc:
        print(f"tcp-fail: {exc.__class__.__name__}: {exc}")

    creds = base64.b64encode(b"Htet:1234").decode("ascii")
    headers = {"Authorization": f"Basic {creds}"}

    for url in [f"http://{HOST}:{PORT}/", f"http://{HOST}:{PORT}/video", f"http://{HOST}:{PORT}/audio.wav"]:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=6) as r:
                print(f"{url} -> {r.status} {r.headers.get('content-type')}")
        except urllib.error.HTTPError as exc:
            print(f"{url} -> HTTP {exc.code}")
        except Exception as exc:
            print(f"{url} -> {exc.__class__.__name__}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
