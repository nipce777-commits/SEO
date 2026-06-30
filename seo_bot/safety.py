"""Safety gates for the Growth Operator.

Hard rules enforced in code (not left to the model's judgement):

- ``emergency_stop`` Redis kill-switch.
- Daily action limits (articles, outreach).
- Do-not-touch list (commerce-critical paths must never be modified).
- Autonomy gating: which actions auto-execute vs. require approval.
- Backup-before-change: no change is allowed without a verified backup.
"""

from __future__ import annotations

import logging
from datetime import datetime

from .config import settings

logger = logging.getLogger(__name__)

# Actions considered "risky" — they spend money, send outward, or change prod.
RISKY_ACTIONS = {
    "send_outreach",
    "create_page",
    "optimize_page",
    "schema",
    "internal_link",
    "ads_adjust",
    "deploy",
}


def _redis_client():
    try:
        import redis  # lazy

        return redis.from_url(settings.redis_url)
    except Exception:
        return None


def emergency_stop_active() -> bool:
    client = _redis_client()
    if not client:
        return False
    try:
        return client.get("emergency_stop") == b"true"
    except Exception:
        return False


def trigger_emergency_stop(reason: str) -> None:
    logger.error("EMERGENCY STOP triggered: %s", reason)
    client = _redis_client()
    if client:
        try:
            client.set("emergency_stop", "true")
        except Exception:
            logger.exception("Could not set emergency_stop in Redis")


def touches_protected_path(target: str) -> bool:
    """True if ``target`` references a commerce-critical / do-not-touch area."""
    if not target:
        return False
    low = str(target).lower()
    return any(token in low for token in settings.do_not_touch_list())


def daily_count(session, action_type: str) -> int:
    from .models import ActionLog  # lazy to keep import-safe

    start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        session.query(ActionLog)
        .filter(ActionLog.action_type == action_type)
        .filter(ActionLog.ts >= start)
        .filter(ActionLog.status == "executed")
        .count()
    )


def within_daily_limit(session, action_type: str) -> bool:
    limits = {
        "draft_article": settings.max_articles_per_day,
        "create_page": settings.max_articles_per_day,
        "send_outreach": settings.max_outreach_per_day,
    }
    cap = limits.get(action_type)
    if cap is None:
        return True
    return daily_count(session, action_type) < cap


def decide_execution(session, action_type: str, target: str) -> tuple[str, str]:
    """Return ``(decision, reason)`` where decision is one of
    ``execute`` | ``queue`` | ``block``.

    ``queue`` means: log as proposed and wait for manual approval.
    """
    if emergency_stop_active():
        return "block", "emergency_stop active"
    if touches_protected_path(target):
        return "block", f"target touches protected path: {target}"
    if not within_daily_limit(session, action_type):
        return "block", f"daily limit reached for {action_type}"

    level = settings.autonomy_level
    is_risky = action_type in RISKY_ACTIONS

    if level == "propose":
        return "queue", "autonomy=propose: all actions await approval"
    if level == "assisted":
        if is_risky:
            return "queue", "autonomy=assisted: risky action awaits approval"
        return "execute", "autonomy=assisted: safe action auto-executed"
    if level == "autonomous":
        return "execute", "autonomy=autonomous: within limits"
    return "queue", f"unknown autonomy level '{level}', defaulting to queue"


def backup_required_and_missing(action_type: str, backup_id: int | None) -> bool:
    """A change action without a verified backup is forbidden."""
    if not settings.require_backup_before_change:
        return False
    if action_type not in RISKY_ACTIONS:
        return False
    return backup_id is None
