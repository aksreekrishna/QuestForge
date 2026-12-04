"""Static checks on the deployment files. They do not replace a real image build or a real CI run
(neither Docker nor GitHub Actions is available in every environment), but they catch drift and mistakes."""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def load(path: Path) -> Any:
    return yaml.safe_load(path.read_text())


def lines(name: str) -> list[str]:
    return [ln.strip() for ln in (ROOT / name).read_text().splitlines()]


# ---------- Dockerfile ----------
def test_dockerfile_is_multistage_non_root_and_secret_free() -> None:
    df = lines("Dockerfile")
    assert sum(ln.startswith("FROM ") for ln in df) >= 2
    users = [i for i, ln in enumerate(df) if ln.startswith("USER ")]
    cmd = next(i for i, ln in enumerate(df) if ln.startswith("CMD "))
    assert users and df[users[-1]] != "USER root" and users[-1] < cmd  # drops root before the app starts
    assert any(ln.startswith("HEALTHCHECK") for ln in df)
    text = "\n".join(df)
    baked = " ".join(
        ln for ln in df if ln.startswith(("ENV ", "ARG "))
    )  # comments may mention secrets; settings must not
    assert (
        "ANTHROPIC_API_KEY" not in baked
        and "QF_METRICS_TOKEN" not in baked
        and "QF_DATABASE_URL" not in baked
    )
    assert not re.search(r"ADD\s+https?://", text)
    assert "PIP_NO_CACHE_DIR=1" in text and "npm ci" in text  # reproducible, small installs
    assert "QF_AUTO_MIGRATE=0" in text and "QF_COOKIE_SECURE=1" in text  # safe defaults for production


def test_dockerfile_copies_only_files_that_exist_and_are_not_ignored() -> None:
    ignored = [ln.rstrip("/") for ln in lines(".dockerignore") if ln and not ln.startswith(("#", "!"))]
    for ln in lines("Dockerfile"):
        m = re.match(r"COPY (?!--from)(.+) \./?\S*$", ln)
        if not m:
            continue
        for src in m.group(1).split():
            src = src.rstrip("/")
            assert (ROOT / src).exists(), f"Dockerfile copies missing path: {src}"
            assert not any(src == i or src.startswith(i + "/") for i in ignored), f".dockerignore hides {src}"
    assert {".env", "**/node_modules", "*.db"} <= set(
        ignored
    )  # secrets and junk stay out of the build context


# ---------- compose ----------
def test_compose_wires_database_migration_and_app_safely() -> None:
    c = load(ROOT / "docker-compose.yml")
    s = c["services"]
    assert (
        {"db", "migrate", "app"} <= set(s)
        and s["redis"]["profiles"] == ["scale"]
        and s["prometheus"]["profiles"] == ["monitoring"]
    )
    assert s["app"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert s["app"]["depends_on"]["db"]["condition"] == "service_healthy" and "healthcheck" in s["db"]
    assert s["app"]["environment"]["QF_AUTO_MIGRATE"] == "0" and s["migrate"]["command"] == [
        "python",
        "-m",
        "scripts.migrate",
    ]
    raw = (ROOT / "docker-compose.yml").read_text()
    assert "${POSTGRES_PASSWORD:?" in raw  # refuses to start without a password
    assert not re.search(
        r"(?i)password:\s*[\"']?(?!\$\{)\w+", raw.replace("POSTGRES_PASSWORD: ${", "")
    )  # no literal passwords
    assert "ANTHROPIC_API_KEY" not in raw  # comes from .env


# ---------- Render blueprint ----------
def test_render_blueprint_is_safe() -> None:
    r = load(ROOT / "render.yaml")
    assert len(r["services"]) == 2 and len(r["databases"]) == 2
    for svc in r["services"]:
        env = {e["key"]: e for e in svc["envVars"]}
        assert (
            svc["runtime"] == "docker" and svc["autoDeploy"] is False
        )  # deploys only through the CI-gated workflow
        assert (
            svc["healthCheckPath"] == "/api/ready" and svc["preDeployCommand"] == "python -m scripts.migrate"
        )
        assert (
            env["ANTHROPIC_API_KEY"]["sync"] is False and "value" not in env["ANTHROPIC_API_KEY"]
        )  # never in git
        assert env["QF_COOKIE_SECURE"]["value"] == "1" and env["QF_AUTO_MIGRATE"]["value"] == "0"
        assert "fromDatabase" in env["QF_DATABASE_URL"] and env["QF_METRICS_TOKEN"]["generateValue"] is True


# ---------- GitHub workflows ----------
def test_workflows_exist_and_parse() -> None:
    assert {p.name for p in WORKFLOWS} == {"ci.yml", "deploy.yml", "evals.yml"}
    assert load(ROOT / ".github" / "dependabot.yml")["updates"]


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_hygiene(path: Path) -> None:
    wf, text = load(path), path.read_text()
    assert wf["permissions"] == {"contents": "read"}  # least privilege by default
    assert "pull_request_target" not in text  # the classic way to leak secrets to fork code
    for use in re.findall(r"uses:\s*(\S+)", text):
        assert re.search(r"@(v?\d[\w.]*|[0-9a-f]{40})$", use), (
            f"{use} must be pinned to a version, not a branch"
        )
    for ln in text.splitlines():
        if "${{ secrets." in ln:
            assert not ln.strip().startswith("run:"), "secrets belong in env:, not inline in a run: line"
    makefile = (ROOT / "Makefile").read_text()
    for target in re.findall(r"run:\s*make (\S+)", text):
        assert re.search(rf"^{re.escape(target)}:", makefile, re.M), f"make {target} does not exist"


def test_ci_covers_every_quality_gate() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text()
    for needed in (
        "make lint",
        "make typecheck",
        "make cov",
        "make test-pg-service",
        "make migrations-roundtrip",
        "npm run typecheck",
        "npm test",
        "npm run build",
        "npm audit",
        "pip-audit",
        "scripts.scan_secrets",
        "npm run e2e",
        "trivy",
        "scripts/smoke.py",
    ):
        assert needed in text, f"CI is missing: {needed}"
    wf = load(ROOT / ".github/workflows/ci.yml")
    assert wf["jobs"]["backend"]["services"]["postgres"]["image"].startswith(
        "postgres:"
    )  # suite runs on Postgres too


def test_deploy_pipeline_is_gated_and_reversible() -> None:
    wf = load(ROOT / ".github/workflows/deploy.yml")
    on = wf.get(True) or wf["on"]  # PyYAML reads the bare key `on` as True
    assert on["workflow_run"]["workflows"] == ["CI"] and on["push"]["tags"] == ["v*"]
    assert (
        wf["jobs"]["production"]["environment"] == "production"
        and wf["jobs"]["staging"]["environment"] == "staging"
    )
    assert "ref" in on["workflow_dispatch"]["inputs"]  # redeploying an older commit is the rollback
    assert "workflow_run.conclusion == 'success'" in wf["jobs"]["staging"]["if"]  # only after green CI
    text = (ROOT / ".github/workflows/deploy.yml").read_text()
    staging, production = text.split("\n  production:\n")
    assert (
        text.count("--expect-release") == 2 and "--full" in staging and "--full" not in production
    )  # prod checks are read-only


def test_live_evals_never_run_for_forks() -> None:
    wf = load(ROOT / ".github/workflows/evals.yml")
    assert "head.repo.full_name == github.repository" in wf["jobs"]["live-eval"]["if"]
    assert "--check evals/baseline.json" in (ROOT / ".github/workflows/evals.yml").read_text()


# ---------- configuration documentation ----------
def test_env_example_lists_every_setting_the_code_reads() -> None:
    used = {m for p in (ROOT / "app").rglob("*.py") for m in re.findall(r'"(QF_[A-Z0-9_]+)"', p.read_text())}
    documented = {ln.split("=")[0] for ln in lines(".env.example") if re.match(r"^QF_[A-Z0-9_]+=", ln)}
    assert used and used <= documented, f"undocumented settings: {sorted(used - documented)}"
    assert documented <= used | {"QF_DB"}, f"documented but unused: {sorted(documented - used)}"
    assert not re.search(
        r"sk-ant-|://(?!user:pass@)\w+:\w+@", (ROOT / ".env.example").read_text()
    )  # no real-looking secrets
