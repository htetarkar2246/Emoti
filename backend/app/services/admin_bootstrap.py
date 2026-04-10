import json

from sqlalchemy.orm import Session

from app.models.models import FaceProfile, User
from app.services.admin_acl import reconcile_single_admin
from app.services.security import hash_password


def reenroll_marker_embedding() -> str:
    return json.dumps([0.0] * 16)


def bootstrap_admin_account(db: Session, username: str, password: str) -> tuple[User, str]:
    user = db.query(User).filter(User.username == username).first()
    status = "updated" if user is not None else "created"

    if user is None:
        user = User(username=username, password_hash=hash_password(password), is_locked=False, is_admin=True)
        db.add(user)
        db.flush()

    user.password_hash = hash_password(password)
    user.is_locked = False
    user.is_admin = True

    profile = db.query(FaceProfile).filter(FaceProfile.user_id == user.id).first()
    marker = reenroll_marker_embedding()
    if profile is None:
        db.add(FaceProfile(user_id=user.id, embedding_vector=marker))
    else:
        profile.embedding_vector = marker

    reconcile_single_admin(db)
    db.commit()
    db.refresh(user)
    return user, status
