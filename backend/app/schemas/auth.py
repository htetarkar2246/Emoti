from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    image_base64: str = Field(min_length=32)


class RegisterResponse(BaseModel):
    status: str
    username: str


class LoginResponse(BaseModel):
    pre_auth_token: str


class LivenessRequest(BaseModel):
    pre_auth_token: str
    blink_score: float
    motion_score: float


class FaceVerifyRequest(BaseModel):
    pre_auth_token: str
    image_base64: str = Field(min_length=32)
    blink_score: float | None = None
    motion_score: float | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class MeResponse(BaseModel):
    username: str
    is_admin: bool
