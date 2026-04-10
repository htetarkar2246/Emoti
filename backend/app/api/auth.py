import json
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.models import FaceProfile, SessionEvent, User
from app.schemas.auth import FaceVerifyRequest, LivenessRequest, LoginRequest, LoginResponse, MeResponse, RefreshRequest, RegisterRequest, RegisterResponse, TokenResponse
from app.services.admin_acl import reconcile_single_admin
from app.services import cache
from app.services import face as face_service
from jose import JWTError
from app.services.security import create_token, decode_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _display_username(username: str) -> str:
    return (username or "").strip()


def _canonical_username(username: str) -> str:
    return _display_username(username).lower()


def _is_reenroll_marker(embedding_json: str) -> bool:
    """Treat all-zero embedding as 'face reset, require first-login re-enroll' marker."""
    try:
        values = json.loads(embedding_json)
    except Exception:
        return False
    if not isinstance(values, list) or len(values) == 0:
        return False
    return all(float(v) == 0.0 for v in values)


def _extract_face_sample(image_base64: str):
    try:
        sample = face_service.extract_face_sample(image_base64)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (ImportError, ModuleNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Face detector backend unavailable") from exc
    if sample is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No face detected in webcam frame")
    return sample


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    username = _display_username(payload.username)
    username_key = _canonical_username(payload.username)
    if len(username) < 3:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Username must be at least 3 characters")

    existing = db.query(User).filter(func.lower(User.username) == username_key).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    sample = _extract_face_sample(payload.image_base64)

    user = User(username=username, password_hash=hash_password(payload.password), is_admin=False)
    db.add(user)
    db.flush()
    db.add(FaceProfile(user_id=user.id, embedding_vector=json.dumps(sample.enhanced_embedding)))
    reconcile_single_admin(db)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")

    return RegisterResponse(status="created", username=user.username)


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, db: Session = Depends(get_db)):
    username = _canonical_username(payload.username)
    allowed = await cache.rate_limit(f"login:{username}", per_seconds=60, max_requests=10)
    if not allowed:
        raise HTTPException(status_code=429, detail="Too many requests")

    user = db.query(User).filter(func.lower(User.username) == username).first()
    if not user or user.is_locked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    pre_auth_token = secrets.token_urlsafe(24)
    await cache.store_pre_auth(pre_auth_token, user.id)
    return LoginResponse(pre_auth_token=pre_auth_token)


@router.post("/liveness")
async def liveness(payload: LivenessRequest):
    user_id = await cache.get_pre_auth_user(payload.pre_auth_token)
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid pre-auth token")
    if not face_service.liveness_passed(payload.blink_score, payload.motion_score):
        raise HTTPException(status_code=401, detail="Liveness failed")
    await cache.mark_liveness_ok(payload.pre_auth_token)
    return {"status": "ok"}


@router.post("/face-verify", response_model=TokenResponse)
async def face_verify(payload: FaceVerifyRequest, db: Session = Depends(get_db)):
    user_id = await cache.get_pre_auth_user(payload.pre_auth_token)
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid pre-auth token")
    has_liveness = await cache.is_liveness_ok(payload.pre_auth_token)
    if not has_liveness:
        if payload.blink_score is None or payload.motion_score is None:
            raise HTTPException(status_code=401, detail="Liveness required")
        if not face_service.liveness_passed(payload.blink_score, payload.motion_score):
            raise HTTPException(status_code=401, detail="Liveness failed")
        await cache.mark_liveness_ok(payload.pre_auth_token)

    profile = db.query(FaceProfile).filter(FaceProfile.user_id == user_id).first()
    user = db.query(User).filter(User.id == user_id).first()
    if not profile or not user:
        raise HTTPException(status_code=401, detail="Face profile not found")
    sample = _extract_face_sample(payload.image_base64)
    probe_embedding = sample.enhanced_embedding
    legacy_probe_embedding = sample.legacy_embedding
    if _is_reenroll_marker(profile.embedding_vector):
        # Recovery flow: first successful password+liveness login after admin reset
        # re-enrolls the new face embedding.
        profile.embedding_vector = json.dumps(probe_embedding)
        profile.updated_at = datetime.utcnow()
        db.add(profile)
    else:
        stored_embedding = json.loads(profile.embedding_vector)
        if len(stored_embedding) == face_service.LEGACY_EMBEDDING_SIZE:
            if not face_service.embeddings_match(profile.embedding_vector, legacy_probe_embedding, threshold=settings.FACE_MATCH_THRESHOLD):
                raise HTTPException(status_code=401, detail="Face verification failed")
            profile.embedding_vector = json.dumps(probe_embedding)
        elif len(stored_embedding) == face_service.FACE_FEATURE_EMBEDDING_SIZE:
            if not face_service.embeddings_match(profile.embedding_vector, probe_embedding, threshold=settings.FACE_MATCH_THRESHOLD):
                raise HTTPException(status_code=401, detail="Face verification failed")
            profile.embedding_vector = face_service.blend_embeddings(profile.embedding_vector, probe_embedding, alpha=0.8)
        else:
            raise HTTPException(status_code=401, detail="Stored face profile is invalid. Re-enrollment required")
        profile.updated_at = datetime.utcnow()
        db.add(profile)

    access = create_token(user.username, minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES, token_type="access")
    refresh = create_token(user.username, minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES, token_type="refresh")
    db.add(SessionEvent(user_id=user.id, auth_strength="password+face+liveness"))
    db.commit()
    return TokenResponse(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        token_payload = decode_token(payload.refresh_token)
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from exc

    if token_payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    username = token_payload.get("sub")
    user = db.query(User).filter(func.lower(User.username) == _canonical_username(username)).first()
    if not user or user.is_locked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    access = create_token(user.username, minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES, token_type="access")
    refresh = create_token(user.username, minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES, token_type="refresh")
    return TokenResponse(access_token=access, refresh_token=refresh)


@router.post("/bootstrap-user")
async def bootstrap_user(payload: dict, db: Session = Depends(get_db)):
    # Development helper for first-run setup.
    if not settings.ALLOW_BOOTSTRAP_USER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="bootstrap-user is disabled")

    username = _display_username(payload.get("username", "demo"))
    username_key = _canonical_username(username)
    password = payload.get("password", "demo1234")
    embedding = payload.get("embedding", [0.1] * 16)
    existing = db.query(User).filter(func.lower(User.username) == username_key).first()
    if existing:
        return {"status": "exists"}
    user = User(username=username, password_hash=hash_password(password), is_admin=False)
    db.add(user)
    db.flush()
    db.add(FaceProfile(user_id=user.id, embedding_vector=json.dumps(embedding)))
    reconcile_single_admin(db)
    db.commit()
    return {"status": "created", "username": username}


@router.get("/me", response_model=MeResponse)
def me(user: User = Depends(current_user)):
    return MeResponse(
        username=user.username,
        is_admin=user.is_admin,
    )
