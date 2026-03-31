import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models.models import DashboardPref, User
from app.schemas.dashboard import DashboardConfig

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/config", response_model=DashboardConfig)
def get_config(user: User = Depends(current_user), db: Session = Depends(get_db)):
    pref = db.query(DashboardPref).filter(DashboardPref.user_id == user.id).first()
    if not pref:
        pref = DashboardPref(user_id=user.id, layout_json="{}", theme="mission", widgets_json="{}")
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return DashboardConfig(layout=json.loads(pref.layout_json), theme=pref.theme, widgets=json.loads(pref.widgets_json))


@router.put("/config", response_model=DashboardConfig)
def put_config(payload: DashboardConfig, user: User = Depends(current_user), db: Session = Depends(get_db)):
    pref = db.query(DashboardPref).filter(DashboardPref.user_id == user.id).first()
    if not pref:
        pref = DashboardPref(user_id=user.id)
        db.add(pref)
    pref.layout_json = json.dumps(payload.layout)
    pref.theme = payload.theme
    pref.widgets_json = json.dumps(payload.widgets)
    db.commit()
    return payload
