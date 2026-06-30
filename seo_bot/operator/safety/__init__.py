"""Phase 1 — the safety foundation: discovery, backup, restore-verify, rollback.

Nothing else in the operator is allowed to change the site until
``establish_safety_foundation`` has produced a *verified* backup with a working
rollback script.
"""

from .foundation import (  # noqa: F401
    discover_server,
    establish_safety_foundation,
    full_backup,
    verify_restore,
    write_rollback_script,
)
