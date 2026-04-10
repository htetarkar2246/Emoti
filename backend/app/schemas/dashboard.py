from typing import Literal

from pydantic import BaseModel, Field


class DashboardConfig(BaseModel):
    layout: dict
    theme: str
    widgets: dict


class DashboardEmotionAnalyzeRequest(BaseModel):
    image_base64: str = Field(min_length=32)
    stream_key: str = Field(default="local-camera", min_length=1, max_length=64)


class DashboardEmotionAnalyzeResponse(BaseModel):
    status: Literal["ok", "no_face", "error"]
    emotion: Literal["angry", "surprised", "happy", "sad", "neutral"] | None
    confidence: float | None
    raw_emotions: dict[str, float] | None = None
    latency_ms: int
