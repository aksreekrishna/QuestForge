"""Backup all quests to JSON: python -m scripts.export backup.json"""

import json
import sys

from app import db
from app import repository as repo

if __name__ == "__main__":
    db.init()
    out = sys.argv[1] if len(sys.argv) > 1 else "backup.json"
    data = repo.export_all()
    with open(out, "w") as f:
        json.dump(data, f, indent=2)
    print(f"exported {len(data)} quests to {out}")
