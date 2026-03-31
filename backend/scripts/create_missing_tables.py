import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app import models as _models  # Ensure metadata is fully registered.
from app.db.session import engine
from app.services.schema_bootstrap import bootstrap_schema


def main() -> None:
    result = bootstrap_schema(engine)
    recreated = result["recreated_tables"]
    print(f"recreated_tables:{','.join(recreated) if recreated else 'none'}")
    print(f"required_tables:{','.join(result['required_tables'])}")


if __name__ == "__main__":
    main()
