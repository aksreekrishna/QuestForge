"""Release step: python -m scripts.migrate [--check]. Run this before starting new app instances
(QF_AUTO_MIGRATE=0 in production). --check only reports and exits 1 if migrations are pending."""

import argparse
import sys

from app import db


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--check", action="store_true", help="do not change anything; exit 1 if not at the latest revision"
    )
    a = ap.parse_args(argv)
    if a.check:
        try:
            current, head = db.migration_status()
        except Exception:  # no alembic_version table yet: a brand new database
            current, head = None, _head()
        print(f"database: {current}  code expects: {head}")
        return 0 if current == head else 1
    db.init()
    current, head = db.migration_status()
    print(f"database is at {current}")
    return 0 if current == head else 1


def _head() -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(db.ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(db.ROOT / "migrations"))
    return ScriptDirectory.from_config(cfg).get_current_head() or ""


if __name__ == "__main__":
    sys.exit(main())
