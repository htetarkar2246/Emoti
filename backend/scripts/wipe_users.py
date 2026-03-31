import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.models.models import ControlSession, DashboardPref, EmotionEvent, FaceProfile, SessionEvent, User


def main() -> None:
    with SessionLocal() as db:
        deleted_face_profiles = db.query(FaceProfile).delete()
        deleted_dashboard_prefs = db.query(DashboardPref).delete()
        deleted_sessions = db.query(SessionEvent).delete()
        deleted_control_sessions = db.query(ControlSession).delete()
        deleted_emotion_events = db.query(EmotionEvent).delete()
        deleted_users = db.query(User).delete()
        db.commit()

    print(f"deleted_users:{deleted_users}")
    print(f"deleted_face_profiles:{deleted_face_profiles}")
    print(f"deleted_dashboard_prefs:{deleted_dashboard_prefs}")
    print(f"deleted_sessions:{deleted_sessions}")
    print(f"deleted_control_sessions:{deleted_control_sessions}")
    print(f"deleted_emotion_events:{deleted_emotion_events}")


if __name__ == "__main__":
    main()
