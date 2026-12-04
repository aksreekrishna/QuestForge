"""Run the whole test suite against a real throwaway PostgreSQL, no Docker needed:
python -m scripts.run_tests_pg [pytest args]        (needs: pip install pgserver "psycopg[binary]")"""

import os
import pathlib
import sys
import tempfile

import pgserver
import pytest


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        server = pgserver.get_server(pathlib.Path(d))
        try:
            os.environ["QF_TEST_DATABASE_URL"] = server.get_uri()
            return int(pytest.main(sys.argv[1:] or ["-q", "-p", "no:cacheprovider"]))
        finally:
            server.cleanup()


if __name__ == "__main__":
    sys.exit(main())
