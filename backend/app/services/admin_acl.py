ADMIN_USERNAME = "Htet"


def parse_admin_usernames(_raw: str = "") -> list[str]:
    return [ADMIN_USERNAME]


def is_admin_username(username: str, _raw_admin_usernames: str = "") -> bool:
    return (username or "").strip() == ADMIN_USERNAME
