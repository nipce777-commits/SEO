"""ServerOperator — command/file access to the StadioGo server.

Two modes (``settings.operator_mode``):

- ``local``  — the operator runs ON the server (preferred). Uses subprocess.
- ``ssh``    — the operator runs on a LAN machine and reaches the server over
               SSH (paramiko, lazy import).

Every mutating file operation passes the do-not-touch guard and requires a
backup reference, so a change can always be rolled back.
"""

from __future__ import annotations

import logging
import shlex
import subprocess
from dataclasses import dataclass

from ..config import settings
from ..safety import touches_protected_path

logger = logging.getLogger(__name__)


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class ServerOperator:
    def __init__(self):
        self.mode = settings.operator_mode
        self._ssh = None

    # ------------------------------------------------------------------ exec
    def _ssh_client(self):
        if self._ssh is not None:
            return self._ssh
        import paramiko  # lazy

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            hostname=settings.server_host,
            username=settings.server_user or None,
            key_filename=settings.server_ssh_key or None,
        )
        self._ssh = client
        return client

    def run(self, command: str, *, timeout: int = 300) -> CommandResult:
        """Run a shell command locally or over SSH."""
        logger.info("[operator:%s] %s", self.mode, command)
        if self.mode == "ssh":
            client = self._ssh_client()
            _, stdout, stderr = client.exec_command(command, timeout=timeout)
            rc = stdout.channel.recv_exit_status()
            return CommandResult(rc, stdout.read().decode(), stderr.read().decode())
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return CommandResult(proc.returncode, proc.stdout, proc.stderr)

    # ------------------------------------------------------------------ files
    def read_file(self, path: str) -> str:
        result = self.run(f"cat {shlex.quote(path)}")
        if not result.ok:
            raise FileNotFoundError(f"cannot read {path}: {result.stderr}")
        return result.stdout

    def write_file(self, path: str, content: str, *, backup_id: int | None = None) -> None:
        """Guarded write. Refuses protected paths and changes without a backup."""
        if touches_protected_path(path):
            raise PermissionError(f"refused: {path} is on the do-not-touch list")
        if settings.require_backup_before_change and backup_id is None:
            raise PermissionError(f"refused: write to {path} requires a verified backup first")
        # Write atomically via a temp file then move, so a failed write can't
        # leave a half-written commerce-adjacent file.
        heredoc = (
            f"cat > {shlex.quote(path)}.optmp <<'__OPERATOR_EOF__'\n"
            f"{content}\n__OPERATOR_EOF__"
        )
        res = self.run(heredoc)
        if not res.ok:
            raise IOError(f"write failed for {path}: {res.stderr}")
        mv = self.run(f"mv {shlex.quote(path)}.optmp {shlex.quote(path)}")
        if not mv.ok:
            raise IOError(f"atomic move failed for {path}: {mv.stderr}")

    def exists(self, path: str) -> bool:
        return self.run(f"test -e {shlex.quote(path)}").ok

    def close(self) -> None:
        if self._ssh is not None:
            try:
                self._ssh.close()
            finally:
                self._ssh = None
