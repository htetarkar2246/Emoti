import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.db.session import Base, SessionLocal, engine
from app.services.admin_bootstrap import bootstrap_admin_account, canonical_admin_username


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create or update the canonical admin account.")
    parser.add_argument("--password", dest="password", help="Admin password for the bootstrap account.")
    return parser.parse_args()


def resolve_password(cli_password: str | None) -> str:
    password = cli_password or os.environ.get("ADMIN_BOOTSTRAP_PASSWORD") or os.environ.get("ADMIN_PASSWORD")

    if not password:
        password = getpass.getpass("Admin password: ").strip()

    if len(password) < 8:
        raise SystemExit("Admin password must be at least 8 characters long.")

    return password


def main() -> None:
    args = parse_args()
    password = resolve_password(args.password)
    username = canonical_admin_username()
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        user, result = bootstrap_admin_account(db, settings.ADMIN_USERNAMES, password)

    print(f"{result}:{user.username}")
    print("face_reenrollment_required:true")
    print(f"database_url:{settings.DATABASE_URL}")
    print(f"canonical_admin_username:{username}")


if __name__ == "__main__":
    main()
