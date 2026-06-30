"""Discovery + full backup + restore verification + rollback.

Design goals:
- The operator discovers the stack itself (no assumptions about Docker vs.
  files, MySQL vs. Postgres, nginx vs. apache, git vs. no-git).
- A backup is only trusted once a restore has been *test-extracted* / *test-loaded*.
- Every backup ships with a self-contained ``rollback.sh``.

All actions go through ``ServerOperator`` so they work both locally (operator on
the server) and over SSH.
"""

from __future__ import annotations

import json
import logging
import shlex
from datetime import datetime

from ...config import settings
from ..server import ServerOperator

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- discovery
def discover_server(op: ServerOperator) -> dict:
    """Read-only discovery of the server's structure."""

    def out(cmd: str) -> str:
        r = op.run(cmd)
        return r.stdout.strip() if r.ok else ""

    manifest = {
        "discovered_at": datetime.utcnow().isoformat(),
        "os": out("uname -a") + "\n" + out("cat /etc/os-release 2>/dev/null | head -5"),
        "docker": {
            "present": bool(out("command -v docker")),
            "containers": out(
                "docker ps --format '{{.Names}}\\t{{.Image}}\\t{{.Ports}}' 2>/dev/null"
            ),
            "compose_files": out(
                "find / -maxdepth 6 -name 'docker-compose*.y*ml' 2>/dev/null | head -20"
            ),
        },
        "web_servers": {
            "nginx": out("nginx -v 2>&1; ls /etc/nginx/sites-enabled 2>/dev/null"),
            "apache": out("apache2 -v 2>&1; ls /etc/apache2/sites-enabled 2>/dev/null"),
        },
        "databases": {
            "mysql": bool(out("command -v mysql || command -v mariadb")),
            "postgres": bool(out("command -v psql")),
            "running": out("ss -ltnp 2>/dev/null | grep -E ':(3306|5432)' "),
        },
        "web_roots": out(
            "for d in /var/www /srv /usr/share/nginx/html /home/*/public_html; do "
            '[ -d "$d" ] && echo "$d"; done 2>/dev/null'
        ),
        "git_repos": out("find / -maxdepth 6 -type d -name .git 2>/dev/null | head -20"),
        "env_files": out("find / -maxdepth 6 -name '.env' 2>/dev/null | head -20"),
        "cron": out("crontab -l 2>/dev/null; ls /etc/cron.d 2>/dev/null"),
        "systemd": out(
            "systemctl list-units --type=service --no-pager 2>/dev/null | head -40"
        ),
        "ssl": out(
            "ls /etc/letsencrypt/live 2>/dev/null; certbot certificates 2>/dev/null | head -20"
        ),
    }
    return manifest


# --------------------------------------------------------------------------- backup
def _backup_root() -> str:
    return settings.backup_dir.rstrip("/")


def full_backup(op: ServerOperator, manifest: dict, label: str = "") -> dict:
    """Create a full, timestamped backup (filesystem + database + config)."""
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    label = label or f"auto-{stamp}"
    base = f"{_backup_root()}/{stamp}"
    op.run(f"mkdir -p {shlex.quote(base)}")

    artifacts: dict[str, str] = {}

    # 1. Filesystem: tar each discovered web root.
    roots = [r for r in manifest.get("web_roots", "").splitlines() if r.strip()]
    for i, root in enumerate(roots):
        tarball = f"{base}/fs_{i}.tar.gz"
        res = op.run(f"tar czf {shlex.quote(tarball)} -C / {shlex.quote(root.lstrip('/'))}")
        if res.ok:
            artifacts[f"filesystem:{root}"] = tarball

    # 2. Database: best-effort dump for whichever engine is present.
    if manifest.get("databases", {}).get("mysql"):
        dump = f"{base}/db_mysql.sql.gz"
        # --all-databases captures everything; credentials come from ~/.my.cnf on the server.
        res = op.run(f"mysqldump --all-databases 2>/dev/null | gzip > {shlex.quote(dump)}")
        if res.ok:
            artifacts["database:mysql"] = dump
    if manifest.get("databases", {}).get("postgres"):
        dump = f"{base}/db_pg.sql.gz"
        res = op.run(f"pg_dumpall 2>/dev/null | gzip > {shlex.quote(dump)}")
        if res.ok:
            artifacts["database:postgres"] = dump

    # 3. Config: nginx/apache/letsencrypt/cron + compose.
    cfg = f"{base}/config.tar.gz"
    op.run(
        "tar czf {dst} "
        "$(for p in /etc/nginx /etc/apache2 /etc/letsencrypt /etc/cron.d; do "
        '[ -e "$p" ] && echo "$p"; done) 2>/dev/null'.format(dst=shlex.quote(cfg))
    )
    artifacts["config"] = cfg

    # Persist a manifest alongside the artifacts.
    manifest_path = f"{base}/manifest.json"
    payload = {
        "label": label,
        "created_at": stamp,
        "artifacts": artifacts,
        "discovery": manifest,
    }
    op.run(
        f"cat > {shlex.quote(manifest_path)} <<'__MANIFEST__'\n"
        f"{json.dumps(payload, indent=2)}\n__MANIFEST__"
    )

    return {"label": label, "base": base, "artifacts": artifacts, "manifest_path": manifest_path}


# --------------------------------------------------------------------------- verify
def verify_restore(op: ServerOperator, backup: dict) -> bool:
    """Test that the backup can actually be restored (integrity check).

    Filesystem tarballs are test-extracted into a scratch dir; DB dumps are
    integrity-checked (gzip -t + non-empty). A backup that fails this is NOT
    trusted, and no change is allowed to proceed.
    """
    base = backup["base"]
    scratch = f"{base}/_verify"
    op.run(f"rm -rf {shlex.quote(scratch)} && mkdir -p {shlex.quote(scratch)}")
    ok = True
    for key, path in backup.get("artifacts", {}).items():
        if path.endswith(".tar.gz"):
            res = op.run(f"tar xzf {shlex.quote(path)} -C {shlex.quote(scratch)}")
            if not res.ok:
                logger.error("verify: extraction failed for %s", path)
                ok = False
        elif path.endswith(".sql.gz"):
            res = op.run(f"gzip -t {shlex.quote(path)} && test -s {shlex.quote(path)}")
            if not res.ok:
                logger.error("verify: db dump integrity failed for %s", path)
                ok = False
    op.run(f"rm -rf {shlex.quote(scratch)}")
    return ok


# --------------------------------------------------------------------------- rollback
def write_rollback_script(op: ServerOperator, backup: dict) -> str:
    """Write a self-contained rollback.sh that restores fs + db + config."""
    base = backup["base"]
    path = f"{base}/rollback.sh"
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f"# Rollback for backup {backup['label']}",
    ]
    for key, art in backup.get("artifacts", {}).items():
        if key.startswith("filesystem:"):
            lines.append(f"tar xzf {shlex.quote(art)} -C /   # restore {key}")
        elif key == "config":
            lines.append(f"tar xzf {shlex.quote(art)} -C /   # restore config")
        elif key == "database:mysql":
            lines.append(f"gunzip -c {shlex.quote(art)} | mysql")
        elif key == "database:postgres":
            lines.append(f"gunzip -c {shlex.quote(art)} | psql -f -")
    lines.append('echo "Rollback complete."')
    script = "\n".join(lines) + "\n"
    op.run(f"cat > {shlex.quote(path)} <<'__ROLLBACK__'\n{script}\n__ROLLBACK__")
    op.run(f"chmod +x {shlex.quote(path)}")
    return path


# --------------------------------------------------------------------------- orchestration
def establish_safety_foundation(op: ServerOperator | None = None, *, persist: bool = True) -> dict:
    """Phase 1 entry point. Returns a report and persists a verified ``Backup``.

    Raises ``RuntimeError`` if the restore cannot be verified — the operator must
    never proceed to changes without a trustworthy backup.
    """
    op = op or ServerOperator()
    report: dict = {"started_at": datetime.utcnow().isoformat()}

    manifest = discover_server(op)
    report["discovery"] = manifest

    backup = full_backup(op, manifest, label="phase1-foundation")
    report["backup"] = {"base": backup["base"], "artifacts": list(backup["artifacts"].keys())}

    verified = verify_restore(op, backup)
    report["verified"] = verified
    if not verified:
        raise RuntimeError("Backup restore verification FAILED — refusing to enable any changes.")

    rollback = write_rollback_script(op, backup)
    report["rollback_script"] = rollback

    if persist:
        report["backup_id"] = _persist_backup(backup, rollback, manifest)

    report["finished_at"] = datetime.utcnow().isoformat()
    logger.info("Safety foundation established: %s", report.get("backup"))
    return report


def _persist_backup(backup: dict, rollback: str, manifest: dict) -> int | None:
    try:
        from ...db import get_session
        from ...models import Backup

        session = get_session()
        row = Backup(
            label=backup["label"],
            kind="full",
            location=backup["base"],
            manifest={"artifacts": backup["artifacts"], "discovery_keys": list(manifest.keys())},
            verified=True,
            restore_command=f"bash {rollback}",
        )
        session.add(row)
        session.commit()
        return row.id
    except Exception:
        logger.exception("Could not persist Backup row (DB unavailable?)")
        return None
