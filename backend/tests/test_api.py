import asyncio
import hashlib
import hmac
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_emoti.db")
os.environ.setdefault("REDIS_URL", "redis://localhost:6399/0")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret")
os.environ.setdefault("CONTROL_HMAC_SECRET", "test-control-secret")
os.environ.setdefault("ROBOT_WS_TOKEN", "test-robot-token")

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import Settings, settings
from app.main import app
from app.db.session import SessionLocal
from app.models.models import ControlSession, DashboardPref, EmotionEvent, FaceProfile, SecurityEvent, SessionEvent, User
from app.services import cache
from app.services import control_emotion as control_emotion_service
from app.services import deepface_emotion as deepface_emotion_service
from app.services import face as face_service
from app.services.admin_acl import legacy_admin_username, reconcile_single_admin
from app.services.control_security import canonical_json, canonical_packet_payload
from app.services.schema_bootstrap import bootstrap_schema, missing_required_tables
from app.services.security import create_token, hash_password, verify_password


client = TestClient(app)
FAKE_FRAME_DATA_URL = "data:image/jpeg;base64,AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def build_emotion_embedding(
    histogram: list[float],
    *,
    brightness: float = 0.5,
    spread: float = 0.12,
    upper_mean: float = 0.5,
    lower_mean: float = 0.5,
    left_mean: float = 0.5,
    right_mean: float = 0.5,
    upper_texture: float = 0.12,
    lower_texture: float = 0.12,
    center_mean: float = 0.5,
) -> list[float]:
    return histogram + [
        brightness,
        spread,
        upper_mean,
        lower_mean,
        left_mean,
        right_mean,
        upper_texture,
        lower_texture,
        center_mean,
    ]


def build_face_sample(
    *,
    legacy: list[float] | None = None,
    enhanced: list[float] | None = None,
) -> face_service.FaceSample:
    return face_service.FaceSample(
        legacy_embedding=legacy or ([0.0] * face_service.LEGACY_EMBEDDING_SIZE),
        enhanced_embedding=enhanced or ([0.0] * face_service.FACE_FEATURE_EMBEDDING_SIZE),
    )


def sign_packet(packet: dict) -> str:
    payload = canonical_packet_payload(packet)
    return hmac.new(
        os.environ["CONTROL_HMAC_SECRET"].encode("utf-8"),
        canonical_json(payload).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_user_with_access_token() -> tuple[User, str]:
    db = SessionLocal()
    try:
        username = f"emotion-{uuid.uuid4().hex[:8]}"
        user = User(username=username, password_hash=hash_password("test-password-123"))
        db.add(user)
        db.commit()
        db.refresh(user)
        access_token = create_token(user.username, minutes=10, token_type="access")
        return user, access_token
    finally:
        db.close()


def create_named_user_with_access_token(
    username: str,
    password: str = "test-password-123",
    *,
    is_locked: bool = False,
    is_admin: bool = False,
) -> tuple[User, str]:
    db = SessionLocal()
    try:
        user = User(username=username, password_hash=hash_password(password), is_locked=is_locked, is_admin=is_admin)
        db.add(user)
        db.commit()
        db.refresh(user)
        access_token = create_token(user.username, minutes=10, token_type="access")
        return user, access_token
    finally:
        db.close()


def delete_user_by_username_case_insensitive(username: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(text("lower(username) = :username")).params(username=username.lower()).first()
        if not user:
            return
        db.query(FaceProfile).filter(FaceProfile.user_id == user.id).delete()
        db.query(DashboardPref).filter(DashboardPref.user_id == user.id).delete()
        db.query(SessionEvent).filter(SessionEvent.user_id == user.id).delete()
        db.query(ControlSession).filter(ControlSession.user_id == user.id).delete()
        db.query(EmotionEvent).filter(EmotionEvent.user_id == user.id).delete()
        db.query(User).filter(User.id == user.id).delete()
        db.commit()
    finally:
        db.close()


def delete_all_users() -> None:
    db = SessionLocal()
    try:
        db.query(FaceProfile).delete()
        db.query(DashboardPref).delete()
        db.query(SessionEvent).delete()
        db.query(ControlSession).delete()
        db.query(EmotionEvent).delete()
        db.query(SecurityEvent).delete()
        db.query(User).delete()
        db.commit()
    finally:
        db.close()


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_endpoint():
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert "status" in body
    assert "checks" in body
    assert "database" in body["checks"]


def test_settings_accept_comma_separated_cors_origins(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    configured = Settings(_env_file=None)
    assert configured.CORS_ORIGINS == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_deepface_normalize_allowed_emotions_excludes_fear_and_disgust():
    normalized = deepface_emotion_service._normalize_allowed_emotions(
        {
            "angry": 10,
            "surprise": 30,
            "happy": 20,
            "sad": 5,
            "neutral": 15,
            "fear": 90,
            "disgust": 80,
        }
    )
    assert set(normalized.keys()) == {"angry", "surprised", "happy", "sad", "neutral"}
    assert normalized["surprised"] == 0.375
    assert normalized["happy"] == 0.25
    assert round(sum(normalized.values()), 4) == 1.0


def test_deepface_pick_emotion_falls_back_to_neutral_for_low_confidence():
    emotion, confidence = deepface_emotion_service._pick_emotion(
        {
            "angry": 0.22,
            "surprised": 0.18,
            "happy": 0.21,
            "sad": 0.17,
            "neutral": 0.22,
        }
    )
    assert emotion == "neutral"
    assert confidence >= 0.22


def test_deepface_smoothing_stabilizes_short_flips():
    key = f"test-smoothing-{uuid.uuid4().hex[:6]}"
    try:
        stable = deepface_emotion_service._smooth_prediction(key, "happy", 0.72)
        assert stable == ("happy", 1.0)
        deepface_emotion_service._smooth_prediction(key, "happy", 0.69)
        stable = deepface_emotion_service._smooth_prediction(key, "sad", 0.55)
        assert stable[0] == "happy"
        assert stable[1] > 0.6
    finally:
        deepface_emotion_service.clear_emotion_history(key)


def test_dashboard_emotion_analyze_returns_detected_result(monkeypatch):
    user, access_token = create_named_user_with_access_token(f"emotion-ui-{uuid.uuid4().hex[:6]}")

    monkeypatch.setattr(
        "app.api.dashboard.analyze_emotion_frame",
        lambda image_base64, smoother_key: deepface_emotion_service.DeepFaceEmotionResult(
            status="ok",
            emotion="happy",
            confidence=0.83,
            raw_emotions={"happy": 0.83, "neutral": 0.17, "angry": 0.0, "surprised": 0.0, "sad": 0.0},
            latency_ms=118,
        ),
    )

    response = client.post(
        "/dashboard/emotion/analyze",
        json={"image_base64": FAKE_FRAME_DATA_URL, "stream_key": "local-camera"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "emotion": "happy",
        "confidence": 0.83,
        "raw_emotions": {"happy": 0.83, "neutral": 0.17, "angry": 0.0, "surprised": 0.0, "sad": 0.0},
        "latency_ms": 118,
    }


def test_dashboard_emotion_analyze_returns_no_face(monkeypatch):
    user, access_token = create_named_user_with_access_token(f"emotion-no-face-{uuid.uuid4().hex[:6]}")

    monkeypatch.setattr(
        "app.api.dashboard.analyze_emotion_frame",
        lambda image_base64, smoother_key: deepface_emotion_service.DeepFaceEmotionResult(
            status="no_face",
            emotion=None,
            confidence=None,
            raw_emotions=None,
            latency_ms=104,
        ),
    )

    response = client.post(
        "/dashboard/emotion/analyze",
        json={"image_base64": FAKE_FRAME_DATA_URL, "stream_key": "local-camera"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "status": "no_face",
        "emotion": None,
        "confidence": None,
        "raw_emotions": None,
        "latency_ms": 104,
    }


def test_dashboard_emotion_analyze_returns_backend_unavailable(monkeypatch):
    user, access_token = create_named_user_with_access_token(f"emotion-backend-{uuid.uuid4().hex[:6]}")

    def raise_backend_unavailable(image_base64, smoother_key):
        raise deepface_emotion_service.DeepFaceBackendUnavailable("DeepFace backend unavailable")

    monkeypatch.setattr("app.api.dashboard.analyze_emotion_frame", raise_backend_unavailable)

    response = client.post(
        "/dashboard/emotion/analyze",
        json={"image_base64": FAKE_FRAME_DATA_URL, "stream_key": "local-camera"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "DeepFace backend unavailable"


def test_register_preserves_username_case_but_login_stays_case_insensitive():
    username = f"KoKyawGyi-{uuid.uuid4().hex[:6]}"
    sample = build_face_sample(
        legacy=[0.02, 0.03, 0.05, 0.06, 0.08, 0.1, 0.12, 0.14, 0.12, 0.1, 0.08, 0.05, 0.03, 0.01, 0.005, 0.005],
        enhanced=[0.02, 0.03, 0.05, 0.06, 0.08, 0.1, 0.12, 0.14, 0.12, 0.1, 0.08, 0.05, 0.03, 0.01, 0.005, 0.005, 0.49, 0.12, 0.48, 0.5, 0.49, 0.51, 0.11, 0.1, 0.5],
    )
    original = face_service.extract_face_sample
    face_service.extract_face_sample = lambda _image_base64: sample

    try:
        register = client.post(
            "/auth/register",
            json={
                "username": username,
                "password": "case-test-123",
                "image_base64": FAKE_FRAME_DATA_URL,
            },
        )
        assert register.status_code == 201
        assert register.json()["username"] == username

        login = client.post(
            "/auth/login",
            json={
                "username": username.lower(),
                "password": "case-test-123",
            },
        )
        assert login.status_code == 200
        assert "pre_auth_token" in login.json()
    finally:
        face_service.extract_face_sample = original


def test_register_first_user_becomes_admin_and_me_reports_true():
    delete_all_users()
    sample = build_face_sample()
    original = face_service.extract_face_sample
    face_service.extract_face_sample = lambda _image_base64: sample
    username = f"first-admin-{uuid.uuid4().hex[:6]}"

    try:
        register = client.post(
            "/auth/register",
            json={
                "username": username,
                "password": "admin-pass-123",
                "image_base64": FAKE_FRAME_DATA_URL,
            },
        )
        assert register.status_code == 201
        assert register.json()["username"] == username

        login = client.post("/auth/login", json={"username": username.lower(), "password": "admin-pass-123"})
        assert login.status_code == 200

        verify = client.post(
            "/auth/face-verify",
            json={
                "pre_auth_token": login.json()["pre_auth_token"],
                "image_base64": FAKE_FRAME_DATA_URL,
                "blink_score": 0.9,
                "motion_score": 0.8,
            },
        )
        assert verify.status_code == 200
        tokens = verify.json()

        me = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
        assert me.status_code == 200
        assert me.json()["username"] == username
        assert me.json()["is_admin"] is True
    finally:
        face_service.extract_face_sample = original
        delete_all_users()


def test_register_non_admin_user_me_reports_false():
    delete_all_users()
    username = f"user-{uuid.uuid4().hex[:6]}"
    sample = build_face_sample()
    original = face_service.extract_face_sample
    face_service.extract_face_sample = lambda _image_base64: sample
    first_username = f"admin-seed-{uuid.uuid4().hex[:6]}"

    try:
        first_register = client.post(
            "/auth/register",
            json={
                "username": first_username,
                "password": "seed-pass-123",
                "image_base64": FAKE_FRAME_DATA_URL,
            },
        )
        assert first_register.status_code == 201

        register = client.post(
            "/auth/register",
            json={
                "username": username,
                "password": "regular-pass-123",
                "image_base64": FAKE_FRAME_DATA_URL,
            },
        )
        assert register.status_code == 201

        login = client.post("/auth/login", json={"username": username, "password": "regular-pass-123"})
        assert login.status_code == 200

        verify = client.post(
            "/auth/face-verify",
            json={
                "pre_auth_token": login.json()["pre_auth_token"],
                "image_base64": FAKE_FRAME_DATA_URL,
                "blink_score": 0.9,
                "motion_score": 0.8,
            },
        )
        assert verify.status_code == 200
        tokens = verify.json()

        me = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
        assert me.status_code == 200
        assert me.json()["is_admin"] is False
    finally:
        face_service.extract_face_sample = original
        delete_all_users()


def test_register_username_duplicate_is_rejected_case_insensitively():
    delete_all_users()
    sample = build_face_sample()
    original = face_service.extract_face_sample
    face_service.extract_face_sample = lambda _image_base64: sample
    username = f"CaseUser-{uuid.uuid4().hex[:6]}"

    try:
        register_admin = client.post(
            "/auth/register",
            json={
                "username": username,
                "password": "admin-pass-123",
                "image_base64": FAKE_FRAME_DATA_URL,
            },
        )
        assert register_admin.status_code == 201

        register_duplicate = client.post(
            "/auth/register",
            json={
                "username": username.lower(),
                "password": "admin-pass-456",
                "image_base64": FAKE_FRAME_DATA_URL,
            },
        )
        assert register_duplicate.status_code == 409
        assert register_duplicate.json()["detail"] == "Username already exists"
    finally:
        face_service.extract_face_sample = original
        delete_all_users()


def test_face_verify_rejects_wrong_face_for_registered_user():
    username = f"user-{uuid.uuid4().hex[:6]}"
    enrolled = build_face_sample(
        legacy=[0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002],
        enhanced=[0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002, 0.47, 0.1, 0.46, 0.49, 0.47, 0.48, 0.1, 0.09, 0.5],
    )
    imposter = build_face_sample(
        legacy=[0.16, 0.15, 0.12, 0.1, 0.08, 0.06, 0.05, 0.04, 0.03, 0.025, 0.02, 0.015, 0.01, 0.008, 0.006, 0.004],
        enhanced=[0.16, 0.15, 0.12, 0.1, 0.08, 0.06, 0.05, 0.04, 0.03, 0.025, 0.02, 0.015, 0.01, 0.008, 0.006, 0.004, 0.29, 0.23, 0.33, 0.25, 0.3, 0.27, 0.21, 0.19, 0.28],
    )
    original = face_service.extract_face_sample
    face_service.extract_face_sample = lambda _image_base64: enrolled

    try:
        register = client.post(
            "/auth/register",
            json={"username": username, "password": "wrong-face-123", "image_base64": FAKE_FRAME_DATA_URL},
        )
        assert register.status_code == 201

        login = client.post("/auth/login", json={"username": username, "password": "wrong-face-123"})
        assert login.status_code == 200
        pre_auth_token = login.json()["pre_auth_token"]

        face_service.extract_face_sample = lambda _image_base64: imposter
        verify = client.post(
            "/auth/face-verify",
            json={
                "pre_auth_token": pre_auth_token,
                "image_base64": FAKE_FRAME_DATA_URL,
                "blink_score": 0.9,
                "motion_score": 0.8,
            },
        )
        assert verify.status_code == 401
        assert verify.json()["detail"] == "Face verification failed"
    finally:
        face_service.extract_face_sample = original


def test_face_verify_upgrades_legacy_profile_after_success():
    username = f"legacy-{uuid.uuid4().hex[:6]}"
    legacy = build_face_sample(
        legacy=[0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002],
        enhanced=[0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002, 0.48, 0.11, 0.47, 0.49, 0.48, 0.49, 0.1, 0.1, 0.49],
    )
    original = face_service.extract_face_sample
    face_service.extract_face_sample = lambda _image_base64: legacy

    db = SessionLocal()
    try:
        user = User(username=username, password_hash=hash_password("legacy-pass-123"))
        db.add(user)
        db.commit()
        db.refresh(user)
        db.execute(
            text(
                "INSERT INTO face_profiles (user_id, embedding_vector, updated_at) VALUES (:user_id, :embedding_vector, CURRENT_TIMESTAMP)"
            ),
            {"user_id": user.id, "embedding_vector": json.dumps(legacy.legacy_embedding)},
        )
        db.commit()
    finally:
        db.close()

    try:
        login = client.post("/auth/login", json={"username": username, "password": "legacy-pass-123"})
        assert login.status_code == 200

        verify = client.post(
            "/auth/face-verify",
            json={
                "pre_auth_token": login.json()["pre_auth_token"],
                "image_base64": FAKE_FRAME_DATA_URL,
                "blink_score": 0.9,
                "motion_score": 0.8,
            },
        )
        assert verify.status_code == 200

        db = SessionLocal()
        try:
            stored = db.execute(
                text("SELECT embedding_vector FROM face_profiles fp JOIN users u ON u.id = fp.user_id WHERE lower(u.username) = :username"),
                {"username": username.lower()},
            ).scalar_one()
            upgraded = json.loads(stored)
            assert len(upgraded) == face_service.FACE_FEATURE_EMBEDDING_SIZE
            assert upgraded == legacy.enhanced_embedding
        finally:
            db.close()
    finally:
        face_service.extract_face_sample = original


def test_admin_delete_all_users_preserves_admin_and_deletes_non_admins():
    delete_all_users()
    admin_user, admin_token = create_named_user_with_access_token(
        f"admin-{uuid.uuid4().hex[:6]}",
        "old-admin-pass",
        is_admin=True,
    )
    user_one, _ = create_named_user_with_access_token(f"user-{uuid.uuid4().hex[:6]}")
    user_two, _ = create_named_user_with_access_token(f"user-{uuid.uuid4().hex[:6]}")

    db = SessionLocal()
    try:
        db.add(FaceProfile(user_id=admin_user.id, embedding_vector=json.dumps([0.11] * face_service.LEGACY_EMBEDDING_SIZE)))
        db.add(FaceProfile(user_id=user_one.id, embedding_vector=json.dumps([0.21] * face_service.LEGACY_EMBEDDING_SIZE)))
        db.add(DashboardPref(user_id=user_one.id, layout_json="{}", theme="mission", widgets_json="{}"))
        db.add(SessionEvent(user_id=user_one.id, auth_strength="password"))
        db.add(ControlSession(user_id=user_one.id, robot_id="robot-1", status="active"))
        db.add(EmotionEvent(user_id=user_two.id, emotion="happy", confidence=0.8))
        db.commit()

        expected_deleted_users = db.query(User).count() - 1
        expected_deleted_related_rows = (
            db.query(FaceProfile).filter(FaceProfile.user_id != admin_user.id).count()
            + db.query(DashboardPref).count()
            + db.query(SessionEvent).count()
            + db.query(ControlSession).count()
            + db.query(EmotionEvent).count()
        )
    finally:
        db.close()

    response = client.delete(
        "/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["deleted_users"] == expected_deleted_users
    assert body["deleted_related_rows"] == expected_deleted_related_rows

    db = SessionLocal()
    try:
        remaining_users = db.query(User).order_by(User.id.asc()).all()
        assert len(remaining_users) == 1
        assert remaining_users[0].username == admin_user.username
        assert remaining_users[0].is_locked is False
        assert remaining_users[0].is_admin is True

        profile = db.query(FaceProfile).filter(FaceProfile.user_id == remaining_users[0].id).first()
        assert profile is not None
        assert json.loads(profile.embedding_vector) == [0.11] * face_service.LEGACY_EMBEDDING_SIZE

        assert db.query(DashboardPref).count() == 0
        assert db.query(SessionEvent).count() == 0
        assert db.query(ControlSession).count() == 0
        assert db.query(EmotionEvent).count() == 0
    finally:
        db.close()
    delete_all_users()


def test_wipe_users_script_removes_users_and_dependent_rows(tmp_path):
    db_path = tmp_path / "wipe-users.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db.session import Base

    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        user = User(username="alpha", password_hash=hash_password("wipe-pass-123"))
        db.add(user)
        db.flush()
        db.add(FaceProfile(user_id=user.id, embedding_vector=json.dumps([0.1] * face_service.LEGACY_EMBEDDING_SIZE)))
        db.add(DashboardPref(user_id=user.id, layout_json="{}", theme="mission", widgets_json="{}"))
        db.add(SessionEvent(user_id=user.id, auth_strength="password"))
        db.add(ControlSession(user_id=user.id, robot_id="robot-1", status="active"))
        db.add(EmotionEvent(user_id=user.id, emotion="happy", confidence=0.9))
        db.commit()

    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["REDIS_URL"] = "redis://localhost:6399/0"
    env["JWT_SECRET"] = "wipe-test-jwt-secret"
    env["CONTROL_HMAC_SECRET"] = "wipe-test-control-secret"
    env["ROBOT_WS_TOKEN"] = "wipe-test-robot-token"

    result = subprocess.run(
        [sys.executable, "scripts/wipe_users.py"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "deleted_users:1" in result.stdout

    with Session(engine) as db:
        assert db.query(User).count() == 0
        assert db.query(FaceProfile).count() == 0
        assert db.query(DashboardPref).count() == 0
        assert db.query(SessionEvent).count() == 0
        assert db.query(ControlSession).count() == 0
        assert db.query(EmotionEvent).count() == 0


def test_schema_bootstrap_recreates_missing_tables_without_touching_existing_rows(tmp_path):
    db_path = tmp_path / "schema-bootstrap.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db.session import Base

    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)

    with Session(engine) as db:
        user = User(username="keeper", password_hash=hash_password("keep-pass-123"))
        db.add(user)
        db.flush()
        db.add(SessionEvent(user_id=user.id, auth_strength="password"))
        db.commit()

    with engine.begin() as conn:
        conn.execute(text("DROP TABLE dashboard_prefs"))
        conn.execute(text("DROP TABLE security_events"))

    assert missing_required_tables(engine) == ["dashboard_prefs", "security_events"]

    result = bootstrap_schema(engine)
    assert result["recreated_tables"] == ["dashboard_prefs", "security_events"]
    assert result["missing_tables"] == []
    assert missing_required_tables(engine) == []

    with Session(engine) as db:
        assert db.query(User).filter(User.username == "keeper").count() == 1
        assert db.query(SessionEvent).count() == 1


def test_create_missing_tables_script_recreates_subset_of_dropped_tables(tmp_path):
    db_path = tmp_path / "create-missing.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    from sqlalchemy import create_engine
    from app.db.session import Base

    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        conn.execute(text("DROP TABLE face_profiles"))
        conn.execute(text("DROP TABLE security_events"))

    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["REDIS_URL"] = "redis://localhost:6399/0"
    env["JWT_SECRET"] = "schema-test-jwt-secret"
    env["CONTROL_HMAC_SECRET"] = "schema-test-control-secret"
    env["ROBOT_WS_TOKEN"] = "schema-test-robot-token"

    result = subprocess.run(
        [sys.executable, "scripts/create_missing_tables.py"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "recreated_tables:face_profiles,security_events" in result.stdout
    assert missing_required_tables(engine) == []


def test_admin_delete_users_rejects_non_admin():
    regular_user, regular_token = create_named_user_with_access_token(f"user-{uuid.uuid4().hex[:6]}")

    response = client.delete(
        "/admin/users",
        headers={"Authorization": f"Bearer {regular_token}"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Admin access required"

    db = SessionLocal()
    try:
        assert db.query(User).filter(User.id == regular_user.id).first() is not None
    finally:
        db.close()


def test_reconcile_single_admin_prefers_legacy_username():
    delete_all_users()
    db = SessionLocal()
    try:
        older = User(username="older-user", password_hash=hash_password("older-pass-123"), is_admin=False)
        legacy = User(username=legacy_admin_username(), password_hash=hash_password("legacy-pass-123"), is_admin=False)
        db.add(older)
        db.flush()
        db.add(legacy)
        db.flush()

        selected = reconcile_single_admin(db)
        db.commit()

        assert selected is not None
        assert selected.username == legacy_admin_username()
        db.refresh(older)
        db.refresh(legacy)
        assert older.is_admin is False
        assert legacy.is_admin is True
    finally:
        db.close()
        delete_all_users()


def test_reconcile_single_admin_falls_back_to_oldest_user():
    delete_all_users()
    db = SessionLocal()
    try:
        first = User(username=f"first-{uuid.uuid4().hex[:6]}", password_hash=hash_password("first-pass-123"), is_admin=False)
        second = User(username=f"second-{uuid.uuid4().hex[:6]}", password_hash=hash_password("second-pass-123"), is_admin=False)
        db.add(first)
        db.flush()
        db.add(second)
        db.flush()

        selected = reconcile_single_admin(db)
        db.commit()

        assert selected is not None
        assert selected.id == first.id
        db.refresh(first)
        db.refresh(second)
        assert first.is_admin is True
        assert second.is_admin is False
    finally:
        db.close()
        delete_all_users()


def test_control_websocket_accepts_valid_signature():
    asyncio.run(cache.store_control_token(1, "test-token", 60))

    with client.websocket_connect("/api/control/live") as websocket:
        websocket.send_json({"session_id": 1, "control_token": "test-token"})
        ready = websocket.receive_json()
        assert ready["type"] == "ready"

        packet = {
            "session_id": "1",
            "seq": 1,
            "ts": 4102444800000,
            "cmd": "happy",
            "payload": {},
        }
        packet["hmac"] = sign_packet(packet)
        packet["ts"] = packet["ts"] - (packet["ts"] - __import__("time").time_ns() // 1_000_000)
        packet["hmac"] = sign_packet(packet)
        websocket.send_json(packet)

        message = websocket.receive_json()
        assert message["type"] == "ack"
        assert message["seq"] == 1


def test_control_websocket_rejects_invalid_signature():
    asyncio.run(cache.store_control_token(2, "bad-token", 60))

    with client.websocket_connect("/api/control/live") as websocket:
        websocket.send_json({"session_id": 2, "control_token": "bad-token"})
        ready = websocket.receive_json()
        assert ready["type"] == "ready"

        websocket.send_json(
            {
                "session_id": "2",
                "seq": 1,
                "ts": __import__("time").time_ns() // 1_000_000,
                "cmd": "happy",
                "payload": {},
                "hmac": "invalid",
            }
        )

        message = websocket.receive_json()
        assert message["type"] == "reject"
        assert message["reason"] == "invalid_hmac"


def test_face_matching_tolerates_small_lighting_shift():
    stored = [0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002]
    probe = [0.006, 0.015, 0.026, 0.045, 0.076, 0.114, 0.138, 0.149, 0.136, 0.112, 0.082, 0.055, 0.028, 0.012, 0.004, 0.002]
    assert face_service.embeddings_match(json.dumps(stored), probe, threshold=0.84) is True


def test_enhanced_face_matching_tolerates_small_capture_shift():
    stored = [0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002, 0.47, 0.1, 0.46, 0.49, 0.47, 0.48, 0.1, 0.09, 0.5]
    probe = [0.012, 0.021, 0.031, 0.048, 0.079, 0.108, 0.128, 0.139, 0.129, 0.109, 0.082, 0.053, 0.031, 0.018, 0.009, 0.003, 0.49, 0.12, 0.47, 0.5, 0.48, 0.47, 0.11, 0.1, 0.51]
    assert face_service.embeddings_match(json.dumps(stored), probe, threshold=0.84) is True


def test_enhanced_face_matching_tolerates_moderate_real_capture_shift():
    stored = [0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002, 0.47, 0.1, 0.46, 0.49, 0.47, 0.48, 0.1, 0.09, 0.5]
    probe = [0.016, 0.023, 0.034, 0.051, 0.075, 0.104, 0.123, 0.133, 0.125, 0.106, 0.084, 0.058, 0.035, 0.022, 0.009, 0.002, 0.51, 0.14, 0.49, 0.51, 0.46, 0.45, 0.12, 0.11, 0.52]
    assert face_service.embeddings_match(json.dumps(stored), probe, threshold=0.84) is True


def test_enhanced_face_matching_tolerates_mirrored_capture():
    stored = [0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002, 0.47, 0.1, 0.46, 0.49, 0.47, 0.48, 0.1, 0.09, 0.5]
    probe = [0.012, 0.021, 0.031, 0.048, 0.079, 0.108, 0.128, 0.139, 0.129, 0.109, 0.082, 0.053, 0.031, 0.018, 0.009, 0.003, 0.49, 0.12, 0.47, 0.5, 0.47, 0.48, 0.11, 0.1, 0.51]
    mirrored_probe = probe[:]
    mirrored_probe[20], mirrored_probe[21] = mirrored_probe[21], mirrored_probe[20]
    assert face_service.embeddings_match(json.dumps(stored), mirrored_probe, threshold=0.84) is True


def test_face_matching_rejects_different_profile():
    stored = [0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002]
    probe = [0.16, 0.15, 0.12, 0.1, 0.08, 0.06, 0.05, 0.04, 0.03, 0.025, 0.02, 0.015, 0.01, 0.008, 0.006, 0.004]
    assert face_service.embeddings_match(json.dumps(stored), probe, threshold=0.84) is False


def test_face_matching_rejects_centered_only_false_positive():
    stored = [0.011, 0.018, 0.029, 0.041, 0.061, 0.089, 0.123, 0.147, 0.132, 0.104, 0.082, 0.061, 0.041, 0.028, 0.019, 0.015]
    probe = [0.072, 0.061, 0.049, 0.041, 0.038, 0.044, 0.057, 0.074, 0.089, 0.097, 0.093, 0.084, 0.071, 0.056, 0.042, 0.032]
    assert face_service.embeddings_match(json.dumps(stored), probe, threshold=0.84) is False


def test_enhanced_face_matching_rejects_similar_histogram_impostor():
    stored = [0.01, 0.02, 0.03, 0.05, 0.08, 0.11, 0.13, 0.14, 0.13, 0.11, 0.08, 0.05, 0.03, 0.02, 0.008, 0.002, 0.47, 0.1, 0.46, 0.49, 0.47, 0.48, 0.1, 0.09, 0.5]
    probe = [0.022, 0.026, 0.031, 0.038, 0.047, 0.058, 0.071, 0.083, 0.089, 0.084, 0.075, 0.063, 0.051, 0.043, 0.037, 0.032, 0.59, 0.08, 0.63, 0.54, 0.31, 0.79, 0.07, 0.14, 0.4]
    assert face_service.embeddings_match(json.dumps(stored), probe, threshold=0.84) is False


def test_heuristic_fallback_infer_emotion_prefers_happy_for_bright_positive_profile():
    emotion, confidence = control_emotion_service.infer_emotion(
        build_emotion_embedding(
            [
                0.0,
                0.0,
                0.0,
                0.01,
                0.02,
                0.03,
                0.04,
                0.05,
                0.06,
                0.08,
                0.09,
                0.1,
                0.12,
                0.14,
                0.13,
                0.13,
            ],
            brightness=0.68,
            spread=0.2,
            upper_mean=0.56,
            lower_mean=0.69,
            upper_texture=0.15,
            lower_texture=0.25,
            center_mean=0.66,
        )
    )
    assert emotion == "happy"
    assert confidence >= 0.6


def test_heuristic_fallback_infer_emotion_keeps_resting_face_neutral():
    emotion, confidence = control_emotion_service.infer_emotion(
        build_emotion_embedding(
            [
                0.01,
                0.02,
                0.03,
                0.04,
                0.06,
                0.08,
                0.1,
                0.11,
                0.11,
                0.1,
                0.09,
                0.08,
                0.07,
                0.05,
                0.03,
                0.02,
            ],
            brightness=0.49,
            spread=0.1,
            upper_mean=0.48,
            lower_mean=0.5,
            upper_texture=0.1,
            lower_texture=0.11,
            center_mean=0.5,
        )
    )
    assert emotion == "neutral"
    assert confidence < 0.75


def test_heuristic_fallback_infer_emotion_requires_stronger_signal_for_sad():
    emotion, _confidence = control_emotion_service.infer_emotion(
        build_emotion_embedding(
            [
                0.12,
                0.12,
                0.11,
                0.1,
                0.09,
                0.08,
                0.07,
                0.06,
                0.06,
                0.05,
                0.04,
                0.03,
                0.03,
                0.02,
                0.01,
                0.01,
            ],
            brightness=0.33,
            spread=0.07,
            upper_mean=0.41,
            lower_mean=0.29,
            upper_texture=0.08,
            lower_texture=0.06,
            center_mean=0.31,
        )
    )
    assert emotion == "sad"


def test_heuristic_fallback_infer_emotion_detects_angry_when_contrast_is_tense():
    emotion, confidence = control_emotion_service.infer_emotion(
        build_emotion_embedding(
            [
                0.0,
                0.02,
                0.08,
                0.12,
                0.13,
                0.08,
                0.04,
                0.03,
                0.03,
                0.04,
                0.05,
                0.07,
                0.09,
                0.1,
                0.07,
                0.05,
            ],
            brightness=0.46,
            spread=0.26,
            upper_mean=0.43,
            lower_mean=0.42,
            left_mean=0.41,
            right_mean=0.49,
            upper_texture=0.29,
            lower_texture=0.17,
            center_mean=0.45,
        )
    )
    assert emotion == "angry"
    assert confidence >= 0.58


def test_heuristic_fallback_infer_emotion_detects_surprised_for_broad_high_variance_profile():
    emotion, confidence = control_emotion_service.infer_emotion(
        build_emotion_embedding(
            [
                0.05,
                0.06,
                0.07,
                0.07,
                0.06,
                0.05,
                0.04,
                0.03,
                0.03,
                0.04,
                0.05,
                0.06,
                0.08,
                0.1,
                0.11,
                0.1,
            ],
            brightness=0.62,
            spread=0.24,
            upper_mean=0.58,
            lower_mean=0.64,
            upper_texture=0.21,
            lower_texture=0.22,
            center_mean=0.64,
        )
    )
    assert emotion == "surprised"
    assert confidence >= 0.58


def test_heuristic_fallback_infer_emotion_returns_lower_confidence_for_ambiguous_case():
    emotion, confidence = control_emotion_service.infer_emotion(
        build_emotion_embedding(
            [
                0.02,
                0.03,
                0.04,
                0.05,
                0.07,
                0.08,
                0.09,
                0.1,
                0.1,
                0.09,
                0.08,
                0.08,
                0.07,
                0.05,
                0.03,
                0.02,
            ],
            brightness=0.52,
            spread=0.14,
            upper_mean=0.5,
            lower_mean=0.53,
            upper_texture=0.13,
            lower_texture=0.14,
            center_mean=0.52,
        )
    )
    assert emotion in {"neutral", "happy", "surprised"}
    assert confidence <= 0.72


def test_stream_source_reports_usb_mode_without_camera_access():
    previous_mode = os.environ.get("STREAM_SOURCE_MODE")
    previous_index = os.environ.get("USB_CAMERA_INDEX")
    from app.core.config import settings

    settings.STREAM_SOURCE_MODE = "usb"
    settings.USB_CAMERA_INDEX = 1
    try:
        capabilities = client.get("/api/stream/camera/capabilities")
        assert capabilities.status_code == 200
        assert capabilities.json() == {
            "snapshot": True,
            "move": False,
            "zoom_in": False,
            "zoom_out": False,
            "zoom_set": False,
        }

        source = client.get("/api/stream/source")
        assert source.status_code == 200
        body = source.json()
        assert body["mode"] == "usb"
        assert body["source_url"] == "usb://camera/1"
        assert body["usb_camera_index"] == 1
    finally:
        settings.STREAM_SOURCE_MODE = previous_mode or "proxy"
        settings.USB_CAMERA_INDEX = int(previous_index or 0)
