"""Assemble an on-prem delivery package and gate it for secrets.

    python scripts/build_delivery.py --image ai-assistans-max:<sha7> --out dist/delivery
    python scripts/build_delivery.py --image <tag> --channel registry \
        --registry-ref ghcr.io/<org>/<name> --out dist/delivery
    python scripts/build_delivery.py --scan-only dist/delivery

The application image is flattened into a new image that keeps only the
runtime files. Every file of the package, including the contents of image
tars, is scanned. A finding removes the package and exits 1.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "delivery"

KEEP_APP = frozenset(
    {"app", "bot.py", "worker.py", "certs", "THIRD_PARTY_NOTICES", "scripts"}
)
KEEP_SCRIPTS = frozenset({"docker-entrypoint.sh"})
KEEP_PATHS = frozenset({"app/docs/screenshots/sample_artist.jpg"})
SITE = "opt/venv/lib/python3.11/site-packages/"

REDIS_SOURCE = "redis:7-alpine"
POSTGRES_SOURCE = "pgvector/pgvector:pg16"

SECRET_PATTERNS: dict[str, re.Pattern[bytes]] = {
    "private_key": re.compile(
        rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----\s*[A-Za-z0-9+/=]{40}"
    ),
    "github_token": re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{40,})"),
    "aws_access_key": re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    "tavily_key": re.compile(rb"\btvly-(?:dev-|prod-)?[A-Za-z0-9]{20,}"),
    "openai_like_key": re.compile(rb"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}"),
    "telegram_token": re.compile(rb"\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b"),
    "slack_token": re.compile(rb"\bxox[abprs]-[A-Za-z0-9-]{20,}"),
    "jwt": re.compile(
        rb"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}"
    ),
    "url_credentials": re.compile(
        rb"\b(?:postgres(?:ql)?|redis|rediss|https?|amqp|mysql)://"
        rb"[A-Za-z0-9._-]{0,64}:[A-Za-z0-9._~%+-]{6,}@[A-Za-z0-9.-]+"
    ),
}
PRIVATE_PATTERNS: dict[str, re.Pattern[bytes]] = {
    "private_org": re.compile(rb"oeshev-ai", re.I),
    "private_host": re.compile(rb"(?:miobot|mrischool)\.ru", re.I),
    "vcs_ssh_url": re.compile(
        rb"(?:git\+)?ssh://git@[A-Za-z0-9.-]+[/:][A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
    ),
    "vcs_https_url": re.compile(rb"git\+https://[A-Za-z0-9.-]+/[A-Za-z0-9_.-]+/"),
    "deploy_key_name": re.compile(rb"assistant_core_deploy", re.I),
}
FORBIDDEN_NAMES = frozenset(
    {".env", ".assistant_core_deploy_key", "id_rsa", "id_ed25519", ".netrc", ".pgpass"}
)
FORBIDDEN_DIRS = frozenset({"audit", ".git", ".ssh", "backups"})
FORBIDDEN_SUFFIXES = (".dump", ".rdb", ".sql.gz", ".backup", ".pgdump")
SECRET_ENV_KEY = re.compile(
    r"(API_KEY|_TOKEN|_SECRET|PASSWORD|_DSN|ACCESS_KEY_ID|SECRET_ACCESS_KEY|_SALT)$"
)
NON_SECRET_ENV = frozenset({"CHARS_PER_TOKEN"})

CHUNK = 4 * 1024 * 1024
OVERLAP = 4096


@dataclass(frozen=True)
class Finding:
    path: str
    rule: str

    def __str__(self) -> str:
        return f"{self.rule}: {self.path}"


# Third-party libraries ship example credentials and VCS URLs in docs.
THIRD_PARTY_SKIP = frozenset(
    {"aws_access_key", "jwt", "url_credentials", "vcs_ssh_url", "vcs_https_url"}
)
# libgnutls embeds a self-test key; redis-cli embeds a sample URL.
ELF_SKIP = frozenset({"private_key", "url_credentials"})
# Debian's snakeoil key ships in the public pgvector image.
UPSTREAM_KEYS = frozenset({"etc/ssl/private/ssl-cert-snakeoil.key"})
FIRST_PARTY = ("app/", "root/", "home/", "tmp/", SITE + "assistant_core")
PLACEHOLDER_PASSWORDS = frozenset(
    {b"secret", b"encoded", b"password", b"urlencoded", b"passwd"}
)


def image_skip(name: str) -> frozenset[str]:
    if name.startswith(FIRST_PARTY) or name.endswith(".dist-info/direct_url.json"):
        return frozenset()
    if name in UPSTREAM_KEYS:
        return THIRD_PARTY_SKIP | {"private_key"}
    return THIRD_PARTY_SKIP


def _placeholder(url: bytes) -> bool:
    userinfo = url.split(b"://", 1)[1].rsplit(b"@", 1)[0]
    return userinfo.split(b":", 1)[1].lower() in PLACEHOLDER_PASSWORDS


class Scanner:
    """Looks for secrets, private URLs and forbidden files."""

    def __init__(
        self,
        *,
        allowed: Iterable[str] = (),
        known_secrets: Iterable[bytes] = (),
    ) -> None:
        self.allowed = [item.encode() for item in allowed if item]
        self.known = [item for item in known_secrets if len(item) >= 8]
        self.findings: list[Finding] = []

    def _add(self, path: str, rule: str) -> None:
        finding = Finding(path, rule)
        if finding not in self.findings:
            self.findings.append(finding)

    def check_path(
        self, path: str, *, inside_image: bool = False, shown: str | None = None
    ) -> None:
        parts = PurePosixPath(path).parts
        if not parts:
            return
        label = shown or path
        name = parts[-1]
        if inside_image and parts[0] not in {"app", "root", "home", "tmp", "opt"}:
            # Only the application trees are judged by name inside an image.
            return
        if name in FORBIDDEN_NAMES or (
            name.startswith(".env.") and name != ".env.example"
        ):
            self._add(label, "forbidden_file")
        if name.endswith(FORBIDDEN_SUFFIXES):
            self._add(label, "database_dump")
        if any(part in FORBIDDEN_DIRS for part in parts[:-1]):
            self._add(label, "forbidden_directory")

    def scan_stream(
        self, path: str, stream: IO[bytes], skip: frozenset[str] = frozenset()
    ) -> None:
        tail = b""
        first = True
        while True:
            chunk = stream.read(CHUNK)
            if not chunk:
                break
            if first and chunk.startswith(b"\x7fELF"):
                skip = skip | ELF_SKIP
            first = False
            data = tail + chunk
            self.scan_bytes(path, data, skip)
            tail = data[-OVERLAP:]

    def scan_bytes(
        self, path: str, data: bytes, skip: frozenset[str] = frozenset()
    ) -> None:
        for allowed in self.allowed:
            data = data.replace(allowed, b"<allowed>")
        for rule, pattern in (*SECRET_PATTERNS.items(), *PRIVATE_PATTERNS.items()):
            if rule in skip:
                continue
            for match in pattern.finditer(data):
                if rule == "url_credentials" and _placeholder(match.group(0)):
                    continue
                self._add(path, rule)
                break
        for secret in self.known:
            if secret in data:
                self._add(path, "known_secret")

    def check_env_example(self, path: str, text: str) -> None:
        for line in text.splitlines():
            match = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(.*)$", line)
            if match is None:
                continue
            key, value = match.group(1), match.group(2).split(" #")[0].strip()
            if key not in NON_SECRET_ENV and SECRET_ENV_KEY.search(key) and value:
                self._add(f"{path}:{key}", "filled_secret_setting")

    def scan_tree(self, root: Path) -> list[Finding]:
        for file in sorted(root.rglob("*")):
            if not file.is_file():
                continue
            rel = file.relative_to(root).as_posix()
            self.check_path(rel)
            if file.suffix == ".tar":
                self.scan_image_tar(file, rel)
                continue
            with file.open("rb") as stream:
                self.scan_stream(rel, stream)
            if file.name == ".env.example":
                self.check_env_example(rel, file.read_text(encoding="utf-8"))
        return self.findings

    def scan_image_tar(self, file: Path, label: str) -> None:
        with tarfile.open(file, "r:*") as outer:
            for member in outer:
                if not member.isfile():
                    continue
                stream = outer.extractfile(member)
                if stream is None:
                    continue
                head = stream.read(512)
                stream.seek(0)
                name = f"{label}!{member.name}"
                if head[:2] == b"\x1f\x8b":
                    with gzip.GzipFile(fileobj=stream) as inner:
                        self.scan_rootfs(inner, name)
                elif head[257:262] == b"ustar":
                    self.scan_rootfs(stream, name)
                else:
                    self.scan_stream(name, stream)

    def scan_rootfs(self, stream: IO[bytes] | gzip.GzipFile, label: str) -> None:
        with tarfile.open(fileobj=stream, mode="r|") as layer:
            for member in layer:
                name = member.name.removeprefix("./").lstrip("/")
                shown = f"{label}!{name}"
                self.check_path(name, inside_image=True, shown=shown)
                if not member.isfile():
                    continue
                content = layer.extractfile(member)
                if content is not None:
                    self.scan_stream(shown, content, image_skip(name))


def run(args: list[str], *, cwd: Path | None = None) -> str:
    result = subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"{' '.join(args[:3])} failed: {result.stderr.strip()[-500:]}"
        )
    return result.stdout.strip()


def inspect_image(ref: str) -> dict[str, object]:
    data = json.loads(run(["docker", "image", "inspect", ref]))
    return dict(data[0])


def keep_member(name: str) -> bool:
    parts = PurePosixPath(name).parts
    if not parts or parts[0] != "app" or len(parts) == 1:
        return True
    if name.rstrip("/") in KEEP_PATHS:
        return True
    top = parts[1]
    if top not in KEEP_APP:
        return False
    if top == "scripts" and len(parts) > 2:
        return parts[2] in KEEP_SCRIPTS
    return "__pycache__" not in parts


def scrub_direct_url(raw: bytes) -> bytes:
    """Keep the commit id and drop the private repository URL."""
    data = json.loads(raw.decode("utf-8"))
    vcs = data.get("vcs_info") or {}
    commit = vcs.get("commit_id", "")
    cleaned = {
        "url": "file:///opt/vendor/assistant-core",
        "vcs_info": {"vcs": "git", "commit_id": commit},
    }
    return json.dumps(cleaned).encode()


def sanitize_rootfs(source: IO[bytes], target: IO[bytes]) -> str:
    """Copy a rootfs tar without build-only files. Returns the core commit."""
    commit = ""
    with (
        tarfile.open(fileobj=source, mode="r|") as src,
        tarfile.open(fileobj=target, mode="w|", format=tarfile.PAX_FORMAT) as dst,
    ):
        for member in src:
            name = member.name.removeprefix("./").lstrip("/")
            if not keep_member(name):
                continue
            content = src.extractfile(member) if member.isfile() else None
            if (
                content is not None
                and name.startswith(SITE + "assistant_core-")
                and name.endswith(".dist-info/direct_url.json")
            ):
                raw = content.read()
                commit = str(
                    (json.loads(raw).get("vcs_info") or {}).get("commit_id", "")
                )
                cleaned = scrub_direct_url(raw)
                member.size = len(cleaned)
                dst.addfile(member, io.BytesIO(cleaned))
                continue
            dst.addfile(member, content)
    return commit


def import_changes(config: dict[str, object]) -> list[str]:
    changes: list[str] = []
    for item in config.get("Env") or []:  # type: ignore[attr-defined]
        key, _, value = str(item).partition("=")
        changes.append(f"ENV {key}={json.dumps(value)}")
    if config.get("WorkingDir"):
        changes.append(f"WORKDIR {config['WorkingDir']}")
    if config.get("User"):
        changes.append(f"USER {config['User']}")
    if config.get("Entrypoint"):
        changes.append(f"ENTRYPOINT {json.dumps(config['Entrypoint'])}")
    if config.get("Cmd"):
        changes.append(f"CMD {json.dumps(config['Cmd'])}")
    ports = config.get("ExposedPorts") or {}
    for port in ports:  # type: ignore[attr-defined]
        changes.append(f"EXPOSE {port}")
    return changes


def sanitize_image(source: str, target: str, work: Path) -> str:
    config = inspect_image(source).get("Config") or {}
    container = run(["docker", "create", source])
    raw = work / "raw.tar"
    clean = work / "clean.tar"
    try:
        run(["docker", "export", "-o", str(raw), container])
    finally:
        run(["docker", "rm", "-f", container])
    with raw.open("rb") as src, clean.open("wb") as dst:
        commit = sanitize_rootfs(src, dst)
    raw.unlink()
    args = ["docker", "import"]
    for change in import_changes(dict(config)):  # type: ignore[call-overload]
        args += ["--change", change]
    run([*args, str(clean), target])
    clean.unlink()
    return commit


INVENTORY_CODE = r"""
import json, re, subprocess, sys
from importlib import metadata
from pathlib import Path
dists = {}
for d in metadata.distributions():
    dists[d.metadata["Name"]] = d.version
fmt = "${Package}\t${Version}\t${source:Package}\t${source:Version}\n"
debs = []
for line in subprocess.check_output(["dpkg-query", "-W", "-f", fmt], text=True).splitlines():
    name, version, src, srcver = line.split("\t")
    c = Path("/usr/share/doc") / name / "copyright"
    text = c.read_text(errors="replace") if c.exists() else ""
    copyleft = bool(re.search(r"\b(L?GPL|GNU General Public License|GNU Lesser General Public License|GNU Library General Public License)", text, re.I))
    debs.append({"name": name, "version": version, "source": src, "source_version": srcver, "copyleft": copyleft})
bundled = []
for b in Path("/opt/venv/lib/python3.11/site-packages/imageio_ffmpeg/binaries").glob("ffmpeg-*"):
    out = subprocess.run([str(b), "-version"], capture_output=True, text=True).stdout
    bundled.append({"file": b.name, "build": out.split()[2] if out else ""})
migrations = sorted(p.name for p in Path("/opt/venv/lib/python3.11/site-packages/assistant_core/memory/migrations").glob("*.sql"))
print(json.dumps({"python": sys.version.split()[0], "debian": Path("/etc/debian_version").read_text().strip(), "python_packages": dists, "debian_packages": debs, "bundled_ffmpeg": bundled, "migrations": migrations}))
"""


def inventory(ref: str) -> dict[str, object]:
    out = run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--entrypoint",
            "python",
            ref,
            "-c",
            INVENTORY_CODE,
        ]
    )
    return dict(json.loads(out))


def source_offer(inv: dict[str, object], digest: str) -> str:
    debs: list[dict[str, object]] = list(inv["debian_packages"])  # type: ignore[call-overload]
    sources = sorted(
        {f"{d['source']}={d['source_version']}" for d in debs if d["copyleft"]}
    )
    lines = [
        "WRITTEN SOURCE OFFER (GPL / LGPL)",
        "=================================",
        "",
        f"Image digest: {digest}",
        "",
        "For at least three years from the date this image is delivered, the",
        "supplier named in the deployment license will provide any third party",
        "with the complete corresponding source code of the GPL and LGPL",
        "components listed below, on a medium customarily used for software",
        "interchange or by download, for a charge no more than the cost of",
        "physically performing source distribution.",
        "",
        "How to obtain it: send a written request to the support contact named",
        "in the deployment license and quote the image digest above.",
        "",
        "Debian sources are also published at",
        "https://snapshot.debian.org/package/<source>/<version>/ and can be",
        "fetched with: apt-get source <source>=<version>",
        "",
        "Bundled FFmpeg:",
    ]
    for item in inv["bundled_ffmpeg"]:  # type: ignore[attr-defined]
        build = str(item["build"])
        commit = re.search(r"-g([0-9a-f]+)", build)
        lines.append(f"  {item['file']} ({build}), GPL-3.0-or-later")
        if commit:
            lines.append(
                f"    https://git.ffmpeg.org/ffmpeg.git commit {commit.group(1)}"
            )
        lines.append("    build scripts: https://github.com/BtbN/FFmpeg-Builds")
    lines += ["", "Debian source packages with GPL or LGPL terms:"]
    lines += [f"  {item}" for item in sources]
    return "\n".join(lines) + "\n"


def render(template: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        template = template.replace(f"@{key}@", value)
    left = re.findall(r"@[A-Z_]+@", template)
    if left:
        raise ValueError(f"unfilled template fields: {sorted(set(left))}")
    return template


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def copy_text(src: Path, dst: Path) -> None:
    write(dst, src.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def image_digest(info: dict[str, object]) -> str:
    return str(info["Id"])


def registry_digest(info: dict[str, object], repo: str) -> str | None:
    for item in info.get("RepoDigests") or []:  # type: ignore[attr-defined]
        name, _, digest = str(item).partition("@")
        if name == repo:
            return digest
    return None


def core_pin() -> str:
    text = (ROOT / "requirements-prod.txt").read_text(encoding="utf-8")
    match = re.search(r"assistant-core @ \S+@([0-9a-f]{40})", text)
    if match is None:
        raise RuntimeError("assistant-core pin not found")
    return match.group(1)


def product_name() -> str:
    text = (TEMPLATES / "docker-compose.yml.tmpl").read_text(encoding="utf-8")
    match = re.search(r"^name:\s*(\S+)", text, re.M)
    if match is None:
        raise RuntimeError("delivery compose template has no name")
    return match.group(1)


def assemble(
    out: Path,
    *,
    version: str,
    images: dict[str, dict[str, str]],
    inv: dict[str, object],
    core: str,
    app_sha: str,
    channel: str,
) -> None:
    values = {
        "VERSION": version,
        "APP_IMAGE": images["app"]["ref"],
        "REDIS_IMAGE": images["redis"]["ref"],
        "POSTGRES_IMAGE": images["postgres"]["ref"],
    }
    write(
        out / "docker-compose.yml",
        render(
            (TEMPLATES / "docker-compose.yml.tmpl").read_text(encoding="utf-8"), values
        ),
    )
    write(
        out / ".env.example",
        render((TEMPLATES / "env.example.tmpl").read_text(encoding="utf-8"), values),
    )
    write(
        out / "RUNBOOK.md",
        render((TEMPLATES / "RUNBOOK.md.tmpl").read_text(encoding="utf-8"), values),
    )
    for sql in sorted((ROOT / "app" / "memory" / "migrations").glob("*.sql")):
        copy_text(sql, out / "migrations" / sql.name)
    shipped = sorted(p.name for p in (out / "migrations").glob("*.sql"))
    if shipped != list(inv["migrations"]):  # type: ignore[call-overload]
        raise RuntimeError("migrations in the checkout differ from the image")
    copy_text(ROOT / "THIRD_PARTY_NOTICES", out / "THIRD_PARTY_NOTICES")
    write(out / "SOURCE_OFFER.txt", source_offer(inv, images["app"]["digest"]))
    for name in ("backup_postgres.sh", "backup_redis.sh", "collect_diagnostics.py"):
        copy_text(ROOT / "scripts" / name, out / "ops" / name)
    manifest = {
        "product": product_name(),
        "version": version,
        "channel": channel,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "core": {"name": "assistant-core", "commit": core},
        "app": {"commit": app_sha},
        "images": images,
        "migrations": shipped,
        "dependencies": {
            "python": inv["python"],
            "debian": inv["debian"],
            "python_packages": dict(
                sorted(
                    dict(inv["python_packages"]).items(), key=lambda kv: kv[0].lower()
                )
            ),  # type: ignore[call-overload]
            "debian_packages": {
                str(d["name"]): str(d["version"])
                for d in sorted(inv["debian_packages"], key=lambda d: str(d["name"]))  # type: ignore[call-overload]
            },
        },
    }
    write(
        out / "manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )


def write_checksums(out: Path) -> None:
    rows = [
        f"{sha256_file(p)}  {p.relative_to(out).as_posix()}"
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "SHA256SUMS"
    ]
    write(out / "SHA256SUMS", "\n".join(rows) + "\n")


def load_known_secrets(path: Path | None) -> Iterator[bytes]:
    if path is None:
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(.+)$", line)
        if (
            match
            and SECRET_ENV_KEY.search(match.group(1))
            and match.group(1) not in NON_SECRET_ENV
        ):
            value = match.group(2).split(" #")[0].strip().strip("\"'")
            if value:
                yield value.encode()


def gate(out: Path, scanner: Scanner) -> int:
    findings = scanner.scan_tree(out)
    if findings:
        print(f"SECRET GATE FAIL: {len(findings)} finding(s)")
        for finding in findings:
            print(f"  {finding}")
        return 1
    print("SECRET GATE PASS")
    return 0


def build(args: argparse.Namespace) -> int:
    out = Path(args.out).resolve()
    if out.exists():
        raise SystemExit(f"{out} already exists")
    app_sha = args.app_sha or run(["git", "rev-parse", "HEAD"], cwd=ROOT)
    version = args.version or app_sha[:7]
    product = product_name()
    core = core_pin()
    out.mkdir(parents=True)
    scanner = Scanner(known_secrets=load_known_secrets(args.known_secrets))
    with tempfile.TemporaryDirectory(prefix="delivery-", dir=args.workdir) as tmp:
        work = Path(tmp)
        local_app = f"{product}:{version}"
        commit = sanitize_image(args.image, local_app, work)
        if commit != core:
            raise RuntimeError(f"image core {commit[:7]} != checkout core {core[:7]}")
        inv = inventory(local_app)
        images: dict[str, dict[str, str]] = {}
        if args.channel == "tar":
            (out / "images").mkdir()
            refs = {
                "app": local_app,
                "redis": f"{product}-redis:{version}",
                "postgres": f"{product}-postgres:{version}",
            }
            run(["docker", "tag", REDIS_SOURCE, refs["redis"]])
            run(["docker", "tag", POSTGRES_SOURCE, refs["postgres"]])
            for role, ref in refs.items():
                target = out / "images" / f"{role}.tar"
                run(["docker", "save", "-o", str(target), ref])
                images[role] = {
                    "ref": ref,
                    "digest": image_digest(inspect_image(ref)),
                    "tar": f"images/{role}.tar",
                }
        else:
            if not args.registry_ref:
                raise SystemExit("--registry-ref is required for the registry channel")
            repo = args.registry_ref
            tagged = f"{repo}:{version}"
            run(["docker", "tag", local_app, tagged])
            scanner.allowed.append(repo.encode())
            probe = work / "probe.tar"
            run(["docker", "save", "-o", str(probe), tagged])
            scanner.scan_image_tar(probe, "app-image")
            probe.unlink()
            if args.push and not scanner.findings:
                run(["docker", "push", tagged])
            info = inspect_image(tagged)
            digest = (
                registry_digest(info, repo) if args.push else None
            ) or image_digest(info)
            images["app"] = {"ref": f"{repo}@{digest}", "digest": digest, "tag": tagged}
            for role, source in (
                ("redis", REDIS_SOURCE),
                ("postgres", POSTGRES_SOURCE),
            ):
                base = inspect_image(source)
                name = source.split(":")[0]
                base_digest = registry_digest(base, name) or image_digest(base)
                images[role] = {"ref": f"{source}@{base_digest}", "digest": base_digest}
        assemble(
            out,
            version=version,
            images=images,
            inv=inv,
            core=core,
            app_sha=app_sha,
            channel=args.channel,
        )
    write_checksums(out)
    code = gate(out, scanner)
    if code:
        shutil.rmtree(out)
        print(f"removed {out}")
        return code
    print(f"delivery package: {out}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", help="local application image to ship")
    parser.add_argument(
        "--out", default=str(ROOT / "dist" / f"delivery-{uuid.uuid4().hex[:6]}")
    )
    parser.add_argument("--channel", choices=("tar", "registry"), default="tar")
    parser.add_argument("--registry-ref", help="registry repository, without tag")
    parser.add_argument("--push", action="store_true", help="push the sanitized image")
    parser.add_argument("--version")
    parser.add_argument("--app-sha")
    parser.add_argument("--workdir", default=None)
    parser.add_argument(
        "--known-secrets", type=Path, help="env file whose secret values must be absent"
    )
    parser.add_argument("--scan-only", type=Path)
    args = parser.parse_args(argv)
    if args.scan_only is None and not args.image:
        parser.error("--image is required")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.scan_only is not None:
        return gate(
            args.scan_only,
            Scanner(known_secrets=load_known_secrets(args.known_secrets)),
        )
    out = Path(args.out).resolve()
    existed = out.exists()
    try:
        return build(args)
    except BaseException:
        if not existed and out.exists():
            shutil.rmtree(out)
        raise


if __name__ == "__main__":
    sys.exit(main())
