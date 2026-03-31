import json

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.models import FaceProfile, User
from app.services.admin_acl import ADMIN_USERNAME
from app.services.security import hash_password


def canonical_admin_username(_raw_admin_usernames: str = "") -> str:
    return ADMIN_USERNAME


def reenroll_marker_embedding() -> str:
    return json.dumps([0.0] * 16)


def bootstrap_admin_account(db: Session, raw_admin_usernames: str, password: str) -> tuple[User, str]:
    username = canonical_admin_username(raw_admin_usernames)
    user = db.query(User).filter(func.lower(User.username) == username.lower()).first()
    status = "updated"

    if user is None:
        user = User(username=username, password_hash=hash_password(password), is_locked=False)
        db.add(user)
        db.flush()
        status = "created"

    user.username = username
    user.password_hash = hash_password(password)
    user.is_locked = False

    profile = db.query(FaceProfile).filter(FaceProfile.user_id == user.id).first()
    marker = reenroll_marker_embedding()
    if profile is None:
        db.add(FaceProfile(user_id=user.id, embedding_vector=marker))
    else:
        profile.embedding_vector = marker

    db.commit()
    db.refresh(user)
    return user, status
