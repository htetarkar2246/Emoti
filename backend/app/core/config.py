from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    ENVIRONMENT: str = "dev"
    ALLOW_BOOTSTRAP_USER: bool = False
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    ADMIN_USERNAMES: str = "Htet"  # Deprecated compatibility setting; admin role is database-backed.
    DATABASE_URL: str = "postgresql+psycopg://emoti:emoti_dev_password@localhost:5432/emoti"
    REDIS_URL: str = "redis://localhost:6379/0"
    JWT_SECRET: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 1440
    FACE_MATCH_THRESHOLD: float = 0.84
    EMOTION_DETECTOR_ENABLE_DEEPFACE: bool = True
    EMOTION_DETECTOR_BACKEND: str = "opencv"
    EMOTION_DETECTOR_TARGET_FPS: float = 3.0
    EMOTION_DETECTOR_CONFIDENCE_THRESHOLD: float = 0.48
    EMOTION_DETECTOR_SMOOTHING_WINDOW: int = 5
    CONTROL_TOKEN_TTL_SECONDS: int = 60
    CONTROL_COMMAND_TTL_SECONDS: int = 300
    STREAM_SOURCE_URL: str = "http://localhost:8080/video"
    STREAM_SOURCE_URLS: str = ""
    STREAM_SOURCE_MODE: str = "proxy"
    STREAM_AUDIO_SOURCE_URL: str = ""
    STREAM_TALK_TARGET_URL: str = ""
    STREAM_TALK_METHOD: str = "POST"
    STREAM_SNAPSHOT_SOURCE_URL: str = ""
    USB_CAMERA_INDEX: int = 0
    USB_CAMERA_WIDTH: int = 640
    USB_CAMERA_HEIGHT: int = 480
    USB_CAMERA_FPS: int = 15
    STREAM_PTZ_MOVE_URL_TEMPLATE: str = ""
    STREAM_ZOOM_IN_URL: str = ""
    STREAM_ZOOM_OUT_URL: str = ""
    STREAM_ZOOM_SET_URL_TEMPLATE: str = ""
    STREAM_SOURCE_USERNAME: str = ""
    STREAM_SOURCE_PASSWORD: str = ""
    STREAM_SOURCE_VERIFY_TLS: bool = True
    STREAM_SOURCE_AUTO_FALLBACK_HTTP: bool = True
    STREAM_SOURCE_CA_CERT_PATH: str = ""
    STREAM_ENFORCE_PRIVATE_SOURCE: bool = True
    STREAM_ALLOWED_SOURCE_NETS: str = "100.64.0.0/10,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
    STREAM_DISABLE_ACCESS_TOKEN_QUERY: bool = True
    CONTROL_HMAC_SECRET: str = "change-me-too"
    ROBOT_WS_TOKEN: str = "change-me-robot-token"
    ROBOT_DEFAULT_ID: str = "robot-1"
    LOG_LEVEL: str = "INFO"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return ["http://localhost:3000", "http://127.0.0.1:3000"]

settings = Settings()
