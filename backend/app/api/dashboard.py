import logging
import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models.models import DashboardPref, User
from app.schemas.dashboard import DashboardConfig, DashboardEmotionAnalyzeRequest, DashboardEmotionAnalyzeResponse
from app.services.deepface_emotion import DeepFaceBackendUnavailable, analyze_emotion_frame

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
logger = logging.getLogger(__name__)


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


@router.post("/emotion/analyze", response_model=DashboardEmotionAnalyzeResponse)
def analyze_local_emotion(payload: DashboardEmotionAnalyzeRequest, user: User = Depends(current_user)):
    try:
        result = analyze_emotion_frame(payload.image_base64, smoother_key=f"user:{user.id}:{payload.stream_key}")
    except DeepFaceBackendUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Emotion analysis failed for user_id=%s", user.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Emotion analysis failed") from exc

    return DashboardEmotionAnalyzeResponse(
        status=result.status,
        emotion=result.emotion,
        confidence=result.confidence,
        raw_emotions=result.raw_emotions,
        latency_ms=result.latency_ms,
    )
