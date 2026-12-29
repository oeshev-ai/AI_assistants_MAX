"""Delivery package assembly, secret gate and diagnostics redaction."""

from __future__ import annotations

import gzip
import io
import json
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest

from scripts import build_delivery as bd
from scripts import collect_diagnostics as cd

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "sha256:" + "a" * 64


def _tar(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def _image_tar(path: Path, files: dict[str, bytes]) -> None:
    layer = gzip.compress(_tar(files))
    path.write_bytes(_tar({"manifest.json": b"[]", "blobs/sha256/layer": layer}))


def _inventory() -> dict[str, object]:
    migrations = sorted(p.name for p in (ROOT / "app/memory/migrations").glob("*.sql"))
    return {
        "python": "3.11.18",
        "debian": "13.8",
        "python_packages": {"structlog": "26.1.0"},
        "debian_packages": [
            {
                "name": "ffmpeg",
                "version": "7:7.1.6-0+deb13u1",
                "source": "ffmpeg",
                "source_version": "7:7.1.6-0+deb13u1",
                "copyleft": True,
            }
        ],
        "bundled_ffmpeg": [
            {"file": "ffmpeg-linux-x86_64-v9.0.2", "build": "n9.0.2-17-g2a571b6068"}
        ],
        "migrations": migrations,
    }


def _package(out: Path) -> Path:
    out.mkdir()
    images = {
        role: {"ref": f"assistant-{role}:abc1234", "digest": DIGEST}
        for role in ("app", "redis", "postgres")
    }
    bd.assemble(
        out,
        version="abc1234",
        images=images,
        inv=_inventory(),
        core="b" * 40,
        app_sha="c" * 40,
        channel="tar",
    )
    bd.write_checksums(out)
    return out


def test_package_from_templates_passes_gate(tmp_path: Path) -> None:
    out = _package(tmp_path / "pkg")
    for name in (
        "docker-compose.yml",
        ".env.example",
        "RUNBOOK.md",
        "THIRD_PARTY_NOTICES",
        "SOURCE_OFFER.txt",
        "manifest.json",
        "ops/collect_diagnostics.py",
        "SHA256SUMS",
    ):
        assert (out / name).is_file(), name
    compose = (out / "docker-compose.yml").read_text(encoding="utf-8")
    assert "build:" not in compose
    assert "assistant-app:abc1234" in compose
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["core"]["commit"] == "b" * 40
    assert manifest["images"]["app"]["digest"] == DIGEST
    assert "ffmpeg=7:7.1.6-0+deb13u1" in (out / "SOURCE_OFFER.txt").read_text()
    assert bd.gate(out, bd.Scanner()) == 0


@pytest.mark.parametrize(
    ("name", "content", "rule"),
    [
        ("notes.txt", b"token ghp_" + b"A" * 36, "github_token"),
        (
            "notes.txt",
            b"-----BEGIN OPENSSH PRIVATE KEY-----\n" + b"A" * 60,
            "private_key",
        ),
        ("notes.txt", b"git+ssh://git@github.com/acme/private.git", "vcs_ssh_url"),
        ("notes.txt", b"https://assist.miobot.ru/", "private_host"),
        ("notes.txt", b"postgresql://postgres:hunter22@db/memory", "url_credentials"),
        (".env", b"X=1", "forbidden_file"),
        ("audit/report.md", b"x", "forbidden_directory"),
        ("memory.dump", b"x", "database_dump"),
    ],
)
def test_gate_fails_on_secret(
    tmp_path: Path, name: str, content: bytes, rule: str
) -> None:
    out = _package(tmp_path / "pkg")
    target = out / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    scanner = bd.Scanner()
    assert bd.gate(out, scanner) == 1
    assert rule in {finding.rule for finding in scanner.findings}


def test_gate_fails_on_filled_env_example(tmp_path: Path) -> None:
    out = _package(tmp_path / "pkg")
    env = out / ".env.example"
    env.write_text(
        env.read_text(encoding="utf-8") + "EXTRA_API_KEY=value\n", encoding="utf-8"
    )
    assert bd.gate(out, bd.Scanner()) == 1


def test_gate_scans_inside_image_layers(tmp_path: Path) -> None:
    _image_tar(
        tmp_path / "app.tar",
        {
            "opt/venv/lib/x-1.dist-info/direct_url.json": (
                b'{"url": "ssh://git@github.com/acme/core.git"}'
            )
        },
    )
    findings = bd.Scanner().scan_tree(tmp_path)
    assert [f.rule for f in findings] == ["vcs_ssh_url"]


def test_gate_flags_forbidden_file_in_image(tmp_path: Path) -> None:
    _image_tar(tmp_path / "app.tar", {"app/.env": b"X=1"})
    findings = bd.Scanner().scan_tree(tmp_path)
    assert [f.rule for f in findings] == ["forbidden_file"]


def test_known_secret_values_are_found(tmp_path: Path) -> None:
    env = tmp_path / "stand.env"
    env.write_text("POLZA_API_KEY=stand-secret-value\n", encoding="utf-8")
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "a.txt").write_text("x stand-secret-value y", encoding="utf-8")
    scanner = bd.Scanner(known_secrets=bd.load_known_secrets(env))
    assert [f.rule for f in scanner.scan_tree(pkg)] == ["known_secret"]


def test_sanitize_rootfs_drops_build_files() -> None:
    direct = json.dumps(
        {
            "url": "ssh://git@github.com/acme/core.git",
            "vcs_info": {"vcs": "git", "commit_id": "d" * 40},
        }
    ).encode()
    source = _tar(
        {
            "app/bot.py": b"print()",
            "app/app/main.py": b"",
            "app/scripts/docker-entrypoint.sh": b"",
            "app/scripts/install_locked.py": b"",
            "app/requirements-prod.txt": b"x",
            "app/docs/DEPLOY.md": b"x",
            "app/.env.example": b"x",
            bd.SITE + "assistant_core-0.1.0.dist-info/direct_url.json": direct,
            "usr/bin/python": b"",
        }
    )
    target = io.BytesIO()
    commit = bd.sanitize_rootfs(io.BytesIO(source), target)
    assert commit == "d" * 40
    with tarfile.open(fileobj=io.BytesIO(target.getvalue())) as archive:
        names = set(archive.getnames())
    assert names == {
        "app/bot.py",
        "app/app/main.py",
        "app/scripts/docker-entrypoint.sh",
        bd.SITE + "assistant_core-0.1.0.dist-info/direct_url.json",
        "usr/bin/python",
    }
    assert b"github.com" not in target.getvalue()


def test_delivery_compose_is_valid(tmp_path: Path) -> None:
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("docker is not installed")
    out = _package(tmp_path / "pkg")
    shutil.copyfile(out / ".env.example", out / ".env")
    result = subprocess.run(  # noqa: S603
        [
            docker,
            "compose",
            "-f",
            str(out / "docker-compose.yml"),
            "--profile",
            "arq",
            "--profile",
            "memory",
            "--profile",
            "backup",
            "config",
            "-q",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_dockerfile_requires_deploy_key() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "--mount=type=secret,id=assistant_core_deploy_key" in dockerfile


def test_diagnostics_drop_personal_data(tmp_path: Path) -> None:
    records = [
        {
            "event": "memory_delete_failed",
            "level": "error",
            "logger": "bot",
            "timestamp": "2026-12-30T00:00:00Z",
            "user_id": 712345678901,
            "chat_id": -1009988776655,
            "error": "TimeoutError",
            "text": "Привет, это моё сообщение",
            "fact": "User lives in Omsk",
            "token": "ghp_" + "B" * 36,
        },
        {
            "event": "User said hello from chat_id=9988776655",
            "level": "warning",
            "error": "connection to postgresql://postgres:pw@db failed",
            "exception": "Traceback\nValueError: secret fact text",
        },
        {
            "event": "retention_executed",
            "level": "info",
            "policy": "fact_decay_180d",
            "kind": "dialogue_or_file_fact",
            "count": 3,
            "at": "2026-12-30T03:00:00+00:00",
        },
    ]
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in records)
    text += "\nraw line with token ghp_" + "C" * 36
    summary = cd.summarize_logs(text, cd.Redactor(b"k"))
    metrics = cd.summarize_metrics(
        '# TYPE errors_total counter\nerrors_total{user="712345678901"} 2\n'
        'errors_total{user="5"} 1\n'
    )
    bundle = {"logs": summary, "metrics": metrics}
    target = cd.write_bundle(bundle, tmp_path / "d.zip")
    payload = zipfile.ZipFile(target).read("diagnostics.json").decode()
    for leaked in (
        "712345678901",
        "9988776655",
        "Привет",
        "Omsk",
        "ghp_",
        "postgresql://",
        "secret fact",
        "hello",
    ):
        assert leaked not in payload
    first, second = summary["recent_errors"]
    assert first["event"] == "memory_delete_failed"
    assert first["error_class"] == "TimeoutError"
    assert first["ids"]["user_id"].startswith("id:")
    assert second["event"] == "unstructured"
    assert second["error_class"] == "ValueError"
    assert summary["retention"][0]["count"] == 3
    assert metrics == {"errors_total": 3.0}


def test_diagnostics_guard_refuses_leaky_bundle(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        cd.write_bundle({"x": "user_id=712345678901"}, tmp_path / "d.zip")
