"""Container health check: exit 0 if the app answers /api/health. Uses only the standard library."""

import os
import sys
import urllib.request


def main() -> int:
    url = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}/api/health"
    try:
        return 0 if urllib.request.urlopen(url, timeout=4).status == 200 else 1  # noqa: S310
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main())
