"""Deploy copies compose, pins postgres digest, and never builds on the VPS."""

from __future__ import annotations

from pathlib import Path

DIGEST = "sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30"


def test_deploy_copies_compose_and_keeps_postgres_digest() -> None:
    text = Path(".github/workflows/deploy.yml").read_text(encoding="utf-8")
    assert "раскомментировать" not in text
    assert "workflow_dispatch:" in text
    assert "workflow_run:" not in text
    assert "tags:" in text
    assert "appleboy/scp-action" in text
    assert "source: docker-compose.yml" in text
    script = text.split("script: |", 1)[1]
    assert (
        "docker compose --profile arq --profile memory pull bot worker redis redis-queue"
        in script
    )
    assert "github.sha" in script
    assert "APP_IMAGE=" in script
    pull = script.index(
        "docker compose --profile arq --profile memory pull bot worker redis redis-queue"
    )
    rewrite = script.index('sed -i "s|^APP_IMAGE=')
    assert pull < rewrite
    assert "if [ ! -f .env ]" in script
    assert "exit 1" in script
    assert " > .env" not in script
    assert "command_timeout: 20m" in text
    assert "concurrency:" in text
    assert "cancel-in-progress: false" in text
    assert DIGEST in script
    assert "docker image inspect -f '{{.Id}}'" in script
    assert "datcollversion" in script
    assert "Config.Image" in script
    assert "postgres-1 Recreate" not in script
    assert "--dry-run" in script
    assert "--no-build" in script
    assert "docker compose build" not in script
    assert (
        "docker compose --profile memory --profile arq up -d --no-build --pull never"
        in script
    )
    ci = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "timeout-minutes:" in ci


def test_compose_pins_running_postgres_digest() -> None:
    text = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert text.count(f"pgvector/pgvector@{DIGEST}") == 2
    assert "pgvector/pgvector:0.8.7-pg16" not in text
    assert "pgvector/pgvector:pg16" not in text
    assert "name: ai_assistants_max" in text
