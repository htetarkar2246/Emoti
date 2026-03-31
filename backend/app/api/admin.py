import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.models import ControlSession, DashboardPref, EmotionEvent, FaceProfile, SecurityEvent, SessionEvent, User
from app.schemas.admin import (
    AdminDeleteUsersResponse,
    AdminResetAccountRequest,
    AdminResetAccountResponse,
    AdminUserActionResponse,
    AdminUserItem,
    AdminUsersResponse,
)
from app.services.admin_acl import is_admin_username, parse_admin_usernames
from app.services.admin_bootstrap import bootstrap_admin_account, reenroll_marker_embedding
router = APIRouter(prefix="/admin", tags=["admin"])


def ensure_admin(user: User) -> None:
    if not is_admin_username(user.username, settings.ADMIN_USERNAMES):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")


def log_admin_event(db: Session, event_type: str, actor_id: int, detail: dict) -> None:
    db.add(
        SecurityEvent(
            type=event_type,
            actor_id=actor_id,
            detail_json=json.dumps(detail),
            timestamp=datetime.utcnow(),
        )
    )


def _delete_user_related_rows(db: Session, user_ids: list[int]) -> int:
    if not user_ids:
        return 0

    deleted_related_rows = 0
    deleted_related_rows += db.execute(delete(FaceProfile).where(FaceProfile.user_id.in_(user_ids))).rowcount or 0
    deleted_related_rows += db.execute(delete(DashboardPref).where(DashboardPref.user_id.in_(user_ids))).rowcount or 0
    deleted_related_rows += db.execute(delete(SessionEvent).where(SessionEvent.user_id.in_(user_ids))).rowcount or 0
    deleted_related_rows += db.execute(delete(ControlSession).where(ControlSession.user_id.in_(user_ids))).rowcount or 0
    deleted_related_rows += db.execute(delete(EmotionEvent).where(EmotionEvent.user_id.in_(user_ids))).rowcount or 0
    return deleted_related_rows


@router.get("/users", response_model=AdminUsersResponse)
def list_users(db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_admin(user)
    admin_usernames = parse_admin_usernames()
    rows = db.query(User).order_by(User.id.asc()).all()
    items = [
        AdminUserItem(
            id=u.id,
            username=u.username,
            is_admin=is_admin_username(u.username),
            is_locked=u.is_locked,
            created_at=u.created_at,
        )
        for u in rows
    ]
    return AdminUsersResponse(total_users=len(items), admin_usernames=admin_usernames, users=items)


@router.delete("/users", response_model=AdminDeleteUsersResponse)
def delete_all_users(db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_admin(user)

    deleted_related_rows = 0
    deleted_related_rows += db.execute(delete(FaceProfile)).rowcount or 0
    deleted_related_rows += db.execute(delete(DashboardPref)).rowcount or 0
    deleted_related_rows += db.execute(delete(SessionEvent)).rowcount or 0
    deleted_related_rows += db.execute(delete(ControlSession)).rowcount or 0
    deleted_related_rows += db.execute(delete(EmotionEvent)).rowcount or 0
    deleted_users = db.execute(delete(User)).rowcount or 0
    log_admin_event(
        db,
        "admin_delete_all_users",
        user.id,
        {"deleted_users": deleted_users, "deleted_related_rows": deleted_related_rows},
    )
    db.commit()

    return AdminDeleteUsersResponse(deleted_users=deleted_users, deleted_related_rows=deleted_related_rows)


@router.post("/reset-admin-account", response_model=AdminResetAccountResponse)
def reset_admin_account(
    payload: AdminResetAccountRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    ensure_admin(user)

    canonical_admin, reset_status = bootstrap_admin_account(db, settings.ADMIN_USERNAMES, payload.password)

    non_admin_users = db.query(User).filter(User.id != canonical_admin.id).all()
    non_admin_user_ids = [item.id for item in non_admin_users]

    deleted_related_rows = _delete_user_related_rows(db, non_admin_user_ids)
    deleted_users = 0
    if non_admin_user_ids:
        deleted_users = db.execute(delete(User).where(User.id.in_(non_admin_user_ids))).rowcount or 0

    profile = db.query(FaceProfile).filter(FaceProfile.user_id == canonical_admin.id).first()
    reenroll_marker = reenroll_marker_embedding()
    if profile is None:
        db.add(FaceProfile(user_id=canonical_admin.id, embedding_vector=reenroll_marker, updated_at=datetime.utcnow()))
    else:
        profile.embedding_vector = reenroll_marker
        profile.updated_at = datetime.utcnow()

    log_admin_event(
        db,
        "admin_reset_account",
        user.id,
        {
            "canonical_admin_username": canonical_admin.username,
            "status": reset_status,
            "deleted_users": deleted_users,
            "deleted_related_rows": deleted_related_rows,
            "face_enrollment_required": True,
        },
    )
    db.commit()

    return AdminResetAccountResponse(
        admin_username=canonical_admin.username,
        status=reset_status,
        deleted_users=deleted_users,
        deleted_related_rows=deleted_related_rows,
        face_enrollment_required=True,
    )


@router.patch("/users/{user_id}/lock", response_model=AdminUserActionResponse)
def set_user_lock(user_id: int, locked: bool, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_admin(user)
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == user.id and locked:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Admin cannot lock own account")

    target.is_locked = locked
    log_admin_event(
        db,
        "admin_lock_user" if locked else "admin_unlock_user",
        user.id,
        {"target_user_id": target.id, "target_username": target.username, "locked": locked},
    )
    db.commit()
    return AdminUserActionResponse(
        user_id=target.id,
        username=target.username,
        action="lock" if locked else "unlock",
        status="ok",
    )


@router.post("/users/{user_id}/reset-face", response_model=AdminUserActionResponse)
def reset_user_face(user_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_admin(user)
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    fallback_embedding = reenroll_marker_embedding()
    profile = db.query(FaceProfile).filter(FaceProfile.user_id == target.id).first()
    if profile:
        profile.embedding_vector = fallback_embedding
        profile.updated_at = datetime.utcnow()
    else:
        db.add(FaceProfile(user_id=target.id, embedding_vector=fallback_embedding, updated_at=datetime.utcnow()))

    log_admin_event(
        db,
        "admin_reset_face_profile",
        user.id,
        {"target_user_id": target.id, "target_username": target.username},
    )
    db.commit()
    return AdminUserActionResponse(
        user_id=target.id,
        username=target.username,
        action="reset_face",
        status="ok",
    )


@router.delete("/users/{user_id}", response_model=AdminUserActionResponse)
def delete_user(user_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_admin(user)
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Admin cannot delete own account")

    db.execute(delete(FaceProfile).where(FaceProfile.user_id == target.id))
    db.execute(delete(DashboardPref).where(DashboardPref.user_id == target.id))
    db.execute(delete(SessionEvent).where(SessionEvent.user_id == target.id))
    db.execute(delete(ControlSession).where(ControlSession.user_id == target.id))
    db.execute(delete(EmotionEvent).where(EmotionEvent.user_id == target.id))
    db.execute(delete(User).where(User.id == target.id))

    log_admin_event(
        db,
        "admin_delete_user",
        user.id,
        {"target_user_id": target.id, "target_username": target.username},
    )
    db.commit()
    return AdminUserActionResponse(
        user_id=target.id,
        username=target.username,
        action="delete_user",
        status="ok",
    )
