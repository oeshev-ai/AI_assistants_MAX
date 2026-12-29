#!/usr/bin/env python3
"""Collect a support bundle from a running deployment.

Run by the customer from the deployment directory:

    python3 ops/collect_diagnostics.py

The bundle holds versions, image digests, container health, recent error
events, counters and the migration schema. Only allowlisted fields are
copied. Tokens, message text and fact text are never read into the bundle.
Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

UTC = timezone.utc  # noqa: UP017 - runs on older customer hosts

EVENT_NAME = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
ERROR_CLASS = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_.]{0,63}(?:Error|Exception|Exit|Timeout|Warning)$"
)
LOGGER_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T[0-9:.]+(?:Z|[+-]\d{2}:\d{2})?$")
HASHED_ID = re.compile(r"^id:[0-9a-f]{12}$")
ID_KEY = re.compile(
    r"(?:^|_)(?:user|chat|peer|from|owner|sender|recipient|actor|member|group|channel|telegram|tg|vk|max)_ids?$|^(?:ids|uid)$"
)
POLICY = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
SAFE_WORD = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
METRIC_LINE = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{.*\})?\s+([-+0-9.eE]+|NaN|[+-]Inf)\s*$"
)
IMAGE_REF = re.compile(r"^[A-Za-z0-9._/:@-]{1,200}$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
EXC_LINE = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Timeout))(?::|$)")

SECRET_LIKE = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,})"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\btvly-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}"),
    re.compile(r"[a-z]+://[^\s/@]*:[^\s/@]+@"),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    re.compile(r"(?i)(?:user|chat|peer|from|owner)_id\s*[=:]\s*-?\d+"),
]


class Redactor:
    """Hashes identifiers with a per-bundle key that is never stored."""

    def __init__(self, key: bytes | None = None) -> None:
        self.key = key or secrets.token_bytes(32)

    def ident(self, value: Any) -> str:
        digest = hmac.new(self.key, str(value).encode(), hashlib.sha256).hexdigest()
        return f"id:{digest[:12]}"


def _match(pattern: re.Pattern[str], value: Any) -> str | None:
    return value if isinstance(value, str) and pattern.match(value) else None


def summarize_event(record: dict[str, Any], redactor: Redactor) -> dict[str, Any]:
    """Keep only structural fields of one log record."""
    event = _match(EVENT_NAME, record.get("event")) or "unstructured"
    out: dict[str, Any] = {
        "event": event,
        "level": _match(SAFE_WORD, record.get("level")) or "unknown",
    }
    stamp = _match(TIMESTAMP, record.get("timestamp"))
    if stamp:
        out["timestamp"] = stamp
    logger = _match(LOGGER_NAME, record.get("logger"))
    if logger:
        out["logger"] = logger
    error = _match(ERROR_CLASS, record.get("error"))
    if error is None and isinstance(record.get("exception"), str):
        for line in reversed(record["exception"].splitlines()):
            found = EXC_LINE.match(line.strip())
            if found:
                error = found.group(1).rsplit(".", 1)[-1]
                break
    if error:
        out["error_class"] = error
    for key in ("reason", "provider", "kind", "status", "stage"):
        word = _match(SAFE_WORD, record.get(key))
        if word:
            out[key] = word
    for key in ("status_code", "attempt", "count"):
        value = record.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            out[key] = value
    ids = {}
    for key, value in record.items():
        if (
            ID_KEY.search(str(key).lower())
            and isinstance(value, (int, str))
            and not isinstance(value, bool)
        ):
            ids[str(key)] = redactor.ident(value)
    if ids:
        out["ids"] = ids
    return out


def retention_record(record: dict[str, Any]) -> dict[str, Any] | None:
    policy = _match(POLICY, record.get("policy"))
    kind = _match(POLICY, record.get("kind"))
    count = record.get("count")
    at = _match(TIMESTAMP, record.get("at"))
    if policy and kind and at and isinstance(count, int):
        return {"policy": policy, "kind": kind, "count": count, "at": at}
    return None


def summarize_logs(text: str, redactor: Redactor, limit: int = 50) -> dict[str, Any]:
    levels: Counter[str] = Counter()
    events: Counter[str] = Counter()
    errors: list[dict[str, Any]] = []
    retention: list[dict[str, Any]] = []
    unparsed = 0
    for line in text.splitlines():
        start = line.find("{")
        if start < 0:
            if line.strip():
                unparsed += 1
            continue
        try:
            record = json.loads(line[start:])
        except ValueError:
            unparsed += 1
            continue
        if not isinstance(record, dict):
            unparsed += 1
            continue
        level = _match(SAFE_WORD, record.get("level")) or "unknown"
        levels[level] += 1
        name = _match(EVENT_NAME, record.get("event"))
        if name:
            events[name] += 1
        if name == "retention_executed":
            item = retention_record(record)
            if item:
                retention.append(item)
        if level in {"warning", "error", "critical", "exception"}:
            errors.append(summarize_event(record, redactor))
    return {
        "levels": dict(levels),
        "top_events": dict(events.most_common(40)),
        "unparsed_lines": unparsed,
        "recent_errors": errors[-limit:],
        "retention": retention[-limit:],
    }


def summarize_metrics(text: str) -> dict[str, float]:
    """Sum counters and gauges by name. Labels are dropped."""
    kinds: dict[str, str] = {}
    totals: dict[str, float] = {}
    for line in text.splitlines():
        if line.startswith("# TYPE "):
            parts = line.split()
            if len(parts) == 4:
                kinds[parts[2]] = parts[3]
            continue
        found = METRIC_LINE.match(line)
        if not found:
            continue
        name, raw = found.groups()
        base = name[: -len("_total")] if name.endswith("_total") else name
        kind = kinds.get(name) or kinds.get(base)
        if kind not in {"counter", "gauge"} or name.startswith(("python_", "process_")):
            continue
        value = float(raw)
        if value != value or value in (float("inf"), float("-inf")):
            continue
        totals[name] = totals.get(name, 0.0) + value
    return dict(sorted(totals.items()))


def summarize_health(body: Any) -> Any:
    if isinstance(body, dict):
        return {
            str(key): summarize_health(value)
            for key, value in body.items()
            if SAFE_WORD.match(str(key)) and key != "timestamp"
        }
    if isinstance(body, str):
        return body if SAFE_WORD.match(body) else "redacted"
    if isinstance(body, bool):
        return body
    return "redacted"


def summarize_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    images = {}
    for role, item in (manifest.get("images") or {}).items():
        if isinstance(item, dict):
            images[str(role)] = {
                "ref": _match(IMAGE_REF, item.get("ref")),
                "digest": _match(DIGEST, item.get("digest")),
            }
    deps = manifest.get("dependencies") or {}
    return {
        "product": manifest.get("product"),
        "version": manifest.get("version"),
        "core_commit": (manifest.get("core") or {}).get("commit"),
        "app_commit": (manifest.get("app") or {}).get("commit"),
        "images": images,
        "migrations": manifest.get("migrations"),
        "python": deps.get("python"),
        "debian": deps.get("debian"),
    }


def check_bundle(payload: str) -> list[str]:
    """Final guard over the serialized bundle."""
    problems = [p.pattern for p in SECRET_LIKE if p.search(payload)]
    if re.search(r"[\u0400-\u04FF]", payload):
        problems.append("free_text")
    return problems


class Docker:
    def __init__(self, compose_dir: Path, project: str | None) -> None:
        self.compose_dir = compose_dir
        self.project = project

    def run(self, args: list[str], timeout: int = 60) -> tuple[int, str]:
        try:
            result = subprocess.run(
                ["docker", *args],
                cwd=self.compose_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return 1, ""
        output = result.stdout
        if args and args[0] == "logs":
            output += result.stderr
        return result.returncode, output

    def compose(self, *args: str) -> tuple[int, str]:
        prefix = ["compose"]
        if self.project:
            prefix += ["-p", self.project]
        return self.run([*prefix, "--profile", "arq", "--profile", "memory", *args])


HTTP_CODE = (
    "import json,os,sys,urllib.request,urllib.error\n"
    "port=os.environ.get(sys.argv[1],sys.argv[2])\n"
    "try:\n"
    "    r=urllib.request.urlopen('http://127.0.0.1:%s%s'%(port,sys.argv[3]),timeout=20)\n"
    "    print(json.dumps({'code':r.status,'body':r.read().decode('utf-8','replace')}))\n"
    "except urllib.error.HTTPError as e:\n"
    "    print(json.dumps({'code':e.code,'body':e.read().decode('utf-8','replace')}))\n"
    "except Exception as e:\n"
    "    print(json.dumps({'code':0,'body':''}))\n"
)

CORE_CODE = (
    "import glob,json\n"
    "p=glob.glob('/opt/venv/lib/python3.11/site-packages/assistant_core-*.dist-info/direct_url.json')\n"
    "d=json.load(open(p[0])) if p else {}\n"
    "print((d.get('vcs_info') or {}).get('commit_id',''))\n"
)

SCHEMA_SQL = (
    "SELECT json_build_object("
    "'server_version', current_setting('server_version'),"
    "'migrations', (SELECT coalesce(json_agg(json_build_object('version', version, 'applied_at', applied_at) ORDER BY version), '[]') FROM schema_migrations),"
    "'rows', json_build_object("
    "'memory_facts', (SELECT count(*) FROM memory_facts),"
    "'memory_files', (SELECT count(*) FROM memory_files),"
    "'memory_chunks', (SELECT count(*) FROM memory_chunks)),"
    "'columns', (SELECT json_object_agg(table_name, cols) FROM (SELECT table_name, json_agg(column_name || ' ' || data_type ORDER BY ordinal_position) cols FROM information_schema.columns WHERE table_schema='public' GROUP BY table_name) t)"
    ")"
)


def fetch(
    docker: Docker, cid: str, env: str, default: str, path: str
) -> tuple[int, str]:
    code, out = docker.run(["exec", cid, "python", "-c", HTTP_CODE, env, default, path])
    if code:
        return 0, ""
    try:
        data = json.loads(out)
    except ValueError:
        return 0, ""
    return int(data.get("code", 0)), str(data.get("body", ""))


def collect(docker: Docker, compose_dir: Path, tail: int) -> dict[str, Any]:
    redactor = Redactor()
    bundle: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "format": 1,
    }
    manifest_path = compose_dir / "manifest.json"
    if manifest_path.is_file():
        bundle["release"] = summarize_manifest(
            json.loads(manifest_path.read_text(encoding="utf-8"))
        )
    _, version = docker.run(["version", "--format", "{{.Server.Version}}"])
    _, compose_version = docker.run(["compose", "version", "--short"])
    bundle["host"] = {
        "docker": version.strip()[:40],
        "compose": compose_version.strip()[:40],
        "platform": sys.platform,
    }

    _, ids = docker.compose("ps", "-a", "-q")
    services: dict[str, Any] = {}
    logs: dict[str, Any] = {}
    for cid in ids.split():
        code, raw = docker.run(["inspect", cid])
        if code:
            continue
        info = json.loads(raw)[0]
        config = info.get("Config") or {}
        state = info.get("State") or {}
        service = (config.get("Labels") or {}).get(
            "com.docker.compose.service", "unknown"
        )
        services[service] = {
            "image": _match(IMAGE_REF, config.get("Image")),
            "image_digest": _match(DIGEST, info.get("Image")),
            "status": _match(SAFE_WORD, state.get("Status")),
            "health": _match(SAFE_WORD, (state.get("Health") or {}).get("Status"))
            or "none",
            "restarts": int(info.get("RestartCount") or 0),
            "exit_code": int(state.get("ExitCode") or 0),
            "oom_killed": bool(state.get("OOMKilled")),
            "started_at": str(state.get("StartedAt", ""))[:40],
        }
        if service in {"bot", "worker"}:
            _, text = docker.run(["logs", "--tail", str(tail), cid])
            logs[service] = summarize_logs(text, redactor)
        if state.get("Status") != "running":
            continue
        if service == "bot":
            _, core = docker.run(["exec", cid, "python", "-c", CORE_CODE])
            core = core.strip()
            bundle["running_core_commit"] = (
                core if re.fullmatch(r"[0-9a-f]{40}", core) else None
            )
            health = {}
            for path in ("/live", "/ready"):
                status, body = fetch(docker, cid, "HEALTH_PORT", "8082", path)
                try:
                    parsed = summarize_health(json.loads(body))
                except ValueError:
                    parsed = None
                health[path.strip("/")] = {"http": status, "body": parsed}
            bundle["health"] = health
            status, body = fetch(docker, cid, "METRICS_PORT", "8083", "/metrics")
            bundle["metrics"] = summarize_metrics(body) if status == 200 else {}
        if service == "postgres":
            code, out = docker.run(
                [
                    "exec",
                    cid,
                    "psql",
                    "-U",
                    "postgres",
                    "-d",
                    "memory",
                    "-At",
                    "-c",
                    SCHEMA_SQL,
                ]
            )
            try:
                bundle["database"] = (
                    json.loads(out) if code == 0 else {"error": "query_failed"}
                )
            except ValueError:
                bundle["database"] = {"error": "query_failed"}
    bundle["services"] = services
    bundle["logs"] = logs
    return bundle


def write_bundle(bundle: dict[str, Any], target: Path) -> Path:
    payload = json.dumps(bundle, indent=2, ensure_ascii=False, sort_keys=True)
    problems = check_bundle(payload)
    if problems:
        raise SystemExit(f"refusing to write bundle: {len(problems)} guard(s) tripped")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("diagnostics.json", payload + "\n")
        archive.writestr(
            "README.txt",
            "Support bundle. Contains versions, digests, health, error event names,\n"
            "counters and schema. Identifiers are hashed with a discarded key.\n",
        )
    return target


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    default_dir = (
        here.parent if (here.parent / "docker-compose.yml").is_file() else Path.cwd()
    )
    parser = argparse.ArgumentParser(description="Collect a support bundle.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=default_dir,
        help="directory with docker-compose.yml",
    )
    parser.add_argument("--project", default=os.environ.get("COMPOSE_PROJECT_NAME"))
    parser.add_argument("--tail", type=int, default=5000, help="log lines per service")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    compose_dir = args.dir.resolve()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = args.out or Path.cwd() / f"diagnostics-{stamp}.zip"
    bundle = collect(Docker(compose_dir, args.project), compose_dir, args.tail)
    write_bundle(bundle, target)
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
