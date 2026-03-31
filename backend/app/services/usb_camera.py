from __future__ import annotations

import importlib
import platform
import threading
import time
from dataclasses import dataclass


@dataclass
class CameraFrame:
    payload: bytes
    captured_at: float
    seq: int
    content_type: str = "image/jpeg"


class UsbCameraService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._latest_frame: CameraFrame | None = None
        self._last_error: str | None = None
        self._config: tuple[int, int, int, int] | None = None

    def ensure_running(self, camera_index: int, width: int, height: int, fps: int) -> None:
        config = (camera_index, width, height, fps)
        with self._lock:
            if self._thread and self._thread.is_alive() and self._config == config:
                return
            self._stop_locked()
            self._stop_event = threading.Event()
            self._latest_frame = None
            self._last_error = None
            self._config = config
            self._thread = threading.Thread(
                target=self._capture_loop,
                args=config,
                daemon=True,
                name="usb-camera-capture",
            )
            self._thread.start()

    def get_frame(self, timeout_seconds: float = 5.0) -> CameraFrame:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            with self._lock:
                if self._latest_frame is not None:
                    return self._latest_frame
                last_error = self._last_error
            if last_error:
                raise RuntimeError(last_error)
            time.sleep(0.05)
        raise RuntimeError("USB camera did not produce a frame in time")

    def status(self) -> dict[str, object]:
        with self._lock:
            return {
                "running": bool(self._thread and self._thread.is_alive()),
                "error": self._last_error,
                "config": self._config,
                "has_frame": self._latest_frame is not None,
            }

    def _stop_locked(self) -> None:
        self._stop_event.set()
        thread = self._thread
        self._thread = None
        if thread and thread.is_alive():
            thread.join(timeout=1.5)

    def _set_error(self, message: str) -> None:
        with self._lock:
            self._last_error = message

    def _store_frame(self, payload: bytes, seq: int) -> None:
        with self._lock:
            self._latest_frame = CameraFrame(payload=payload, captured_at=time.time(), seq=seq)
            self._last_error = None

    def _capture_loop(self, camera_index: int, width: int, height: int, fps: int) -> None:
        try:
            cv2 = importlib.import_module("cv2")
        except Exception as exc:
            self._set_error(f"OpenCV is not installed: {exc}")
            return

        capture_backend = getattr(cv2, "CAP_DSHOW", None) if platform.system().lower() == "windows" else None
        cap = cv2.VideoCapture(camera_index, capture_backend) if capture_backend is not None else cv2.VideoCapture(camera_index)
        if not cap or not cap.isOpened():
            self._set_error(f"Unable to open USB camera index {camera_index}")
            if cap:
                cap.release()
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)

        seq = 0
        try:
            while not self._stop_event.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    self._set_error("USB camera frame read failed")
                    time.sleep(0.1)
                    continue

                encoded_ok, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                if not encoded_ok:
                    self._set_error("USB camera frame encode failed")
                    time.sleep(0.05)
                    continue

                seq += 1
                self._store_frame(buffer.tobytes(), seq)
                time.sleep(max(0.01, 1.0 / max(1, fps)))
        finally:
            cap.release()


usb_camera_service = UsbCameraService()
