import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.db.session import Base, SessionLocal, engine
from app.services.admin_bootstrap import bootstrap_admin_account


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Emergency recovery: create or promote a single admin account.")
    parser.add_argument("--username", dest="username", required=True, help="Username to create or promote as admin.")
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
    username = args.username.strip()
    if len(username) < 3:
        raise SystemExit("Admin username must be at least 3 characters long.")
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        user, result = bootstrap_admin_account(db, username, password)

    print(f"{result}:{user.username}")
    print("face_reenrollment_required:true")
    print(f"admin_username:{user.username}")


if __name__ == "__main__":
    main()
