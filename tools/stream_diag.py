import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    backend_dir = repo_root / "backend"

    venv_python = backend_dir / "venv" / "Scripts" / "python.exe"
    python_cmd = str(venv_python) if venv_python.exists() else "python"

    proc = subprocess.Popen(
        [python_cmd, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001"],
        cwd=str(backend_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    try:
        time.sleep(2.5)
        url = "http://127.0.0.1:8001/stream/robot?v=diag"
        print(f"REQUEST {url}")
        try:
            with urllib.request.urlopen(url, timeout=12) as resp:
                print(f"HTTP {resp.status}")
                print("HEADERS")
                for k, v in resp.headers.items():
                    print(f"{k}: {v}")
                # Do not block waiting for endless stream body.
                chunk = resp.read(256)
                print(f"BODY_BYTES_READ {len(chunk)}")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            print(f"HTTP {exc.code}")
            print(body)
        except Exception as exc:
            print(f"REQUEST_ERROR {exc.__class__.__name__}: {exc}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)

    print("SERVER_LOG_START")
    if proc.stdout:
        for line in proc.stdout:
            print(line.rstrip("\n"))
    print("SERVER_LOG_END")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
