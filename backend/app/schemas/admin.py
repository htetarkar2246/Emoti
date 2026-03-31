from datetime import datetime

from pydantic import BaseModel, Field


class AdminUserItem(BaseModel):
    id: int
    username: str
    is_admin: bool
    is_locked: bool
    created_at: datetime


class AdminUsersResponse(BaseModel):
    total_users: int
    admin_usernames: list[str]
    users: list[AdminUserItem]


class AdminDeleteUsersResponse(BaseModel):
    deleted_users: int
    deleted_related_rows: int


class AdminUserActionResponse(BaseModel):
    user_id: int
    username: str
    action: str
    status: str


class AdminResetAccountRequest(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class AdminResetAccountResponse(BaseModel):
    admin_username: str
    status: str
    deleted_users: int
    deleted_related_rows: int
    face_enrollment_required: bool
