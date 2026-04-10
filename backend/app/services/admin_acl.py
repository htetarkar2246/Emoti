from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.models import User


LEGACY_ADMIN_USERNAME = "Htet"


def legacy_admin_username() -> str:
    return LEGACY_ADMIN_USERNAME


def admin_usernames(db: Session) -> list[str]:
    rows = db.query(User).filter(User.is_admin.is_(True)).order_by(User.created_at.asc(), User.id.asc()).all()
    return [item.username for item in rows]


def is_admin_user(user: User | None) -> bool:
    return bool(user and user.is_admin)


def reconcile_single_admin(db: Session) -> User | None:
    users = db.query(User).order_by(User.created_at.asc(), User.id.asc()).all()
    if not users:
        return None

    selected = next((item for item in users if item.username == LEGACY_ADMIN_USERNAME), users[0])
    for item in users:
        item.is_admin = item.id == selected.id
    db.flush()
    return selected
