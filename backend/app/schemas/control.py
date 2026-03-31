from pydantic import BaseModel, Field


class ControlSessionStartResponse(BaseModel):
    session_id: int
    control_token: str
    ttl_seconds: int


class ControlPacket(BaseModel):
    session_id: str
    seq: int
    ts: int
    cmd: str = Field(min_length=1, max_length=64)
    payload: dict = Field(default_factory=dict)
    hmac: str
