.RECIPEPREFIX = >
.PHONY: test-pg test-pg-service migrations-roundtrip ci cov evals-sim test-ui install run test lint fmt typecheck check audit
install:
> pip install -r requirements.txt -r requirements-dev.txt
run:
> uvicorn app.main:app --reload
test:
> pytest -q
lint:
> ruff check .
fmt:
> ruff format . && ruff check --fix .
typecheck:
> mypy app scripts evals
check: lint typecheck cov
audit:
> pip-audit -r requirements.txt
> cd frontend && npm audit
> python -m scripts.scan_secrets app docs scripts static frontend/src frontend/dist README.md .env.example
cov:
> pytest -q --cov --cov-report=term-missing
evals-sim:
> python -m evals.run --provider simulated
test-ui:
> cd frontend && npm test
test-pg:
> python -m scripts.run_tests_pg
test-pg-service:
> pytest -q
migrations-roundtrip:
> rm -f /tmp/qf-roundtrip.db
> QF_DB=/tmp/qf-roundtrip.db alembic upgrade head
> QF_DB=/tmp/qf-roundtrip.db alembic downgrade base
> QF_DB=/tmp/qf-roundtrip.db alembic upgrade head
ci: lint typecheck cov test-pg migrations-roundtrip audit test-ui
