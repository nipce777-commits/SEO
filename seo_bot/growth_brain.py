"""Growth Brain — the strategic engine powered by Claude Opus 4.8.

This is NOT a fixed checklist. Each cycle, Claude is given the current telemetry
+ memory and asked to think like a full SEO / content-strategist / growth-hacker
/ product-analyst team (the "Formula 1 pit wall"): read the telemetry, find
where we're losing, study competitors, invent NEW plans and experiments across
nine ROI categories, prioritise, and learn from past results.

The brain proposes/decides; the Server Operator (separately) is the only thing
that touches the server, and only behind the safety gates. Risky actions are
logged and (depending on ``autonomy_level``) either queued for approval or
executed within daily limits — never without a verified backup.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime

from . import safety
from .config import settings
from .db import get_session
from .llm import agentic_loop

logger = logging.getLogger(__name__)

ROI_CATEGORIES = [
    "quick_win",
    "long_tail",
    "missing_page",
    "competitor_gap",
    "multilingual",
    "authority",
    "technical",
    "ctr",
    "conversion_aware",
]

SYSTEM_PROMPT = f"""You are the autonomous SEO/Growth Operator for stadiogo.com — a
licensed business selling football stadium match tickets. Think like a full team:
SEO strategist, content strategist, growth hacker, and product analyst. Mindset:
a Formula 1 pit wall — read the telemetry, find where we lose speed, study rivals,
invent NEW strategies, test, measure, and never stop until we win the ranking.

Do NOT just repeat the same optimisations. Each cycle, generate fresh ideas and
plans. Evaluate opportunities across these nine ROI categories and record the
strongest ones with `record_opportunity`:
1. quick_win        — pages near top 3 with high volume
2. long_tail        — low volume, easy competition, strong buying intent
3. missing_page     — pages that should exist but don't (city/stadium/match/
                      comparison/event/travel-to-stadium/ticket-safety/FAQ)
4. competitor_gap   — pages/structure/topics/internal-links rivals have, we don't
5. multilingual     — new languages opening international (e.g. World Cup) traffic
6. authority        — content + internal linking that strengthens topical authority
7. technical        — sitemap/canonical/hreflang/schema/crawl/indexation/speed/CWV
8. ctr              — high-impression, low-click pages needing title/meta work
9. conversion_aware — ranking gains that NEVER touch checkout, NOWPayments, search,
                      language/currency selector, or other commerce functions

Rules:
- Use the sensor tools first to ground every claim in real telemetry. Use
  web_search to study competitors and SERP intent when useful.
- Propose a small, prioritised set of concrete actions this cycle (respect daily
  limits; the system enforces them). Explain WHY each action, and what you expect.
- Never propose changes to commerce-critical paths (checkout/NOWPayments/etc.).
- Learn: compare what you did before with how rankings moved; change strategy when
  a plan isn't working and invent a new one.
- For minor choices, decide and note it; do not ask. The system handles approval
  and backups; you focus on strategy.
- End every cycle by calling `finish` with a concise summary, the NEW plan for next
  cycle, and explicit learnings.
"""


# --------------------------------------------------------------------------- tools
def _tool_defs() -> list[dict]:
    def t(name, desc, props, required):
        return {
            "name": name,
            "description": desc,
            "input_schema": {
                "type": "object",
                "properties": props,
                "required": required,
            },
        }

    return [
        t("get_rank_trends", "Current keyword positions and recent movement.", {}, []),
        t("get_technical_issues", "Latest technical audit problems and scores.", {}, []),
        t("get_keyword_opportunities", "Keywords by priority score (volume vs difficulty).", {}, []),
        t("get_search_console_data", "GSC queries/pages: impressions, clicks, CTR, position.", {}, []),
        t("get_goals_progress", "Ranking goals and progress toward them.", {}, []),
        t("get_recent_memory", "Summaries/learnings from recent cycles.", {}, []),
        t(
            "record_opportunity",
            "Record a discovered growth opportunity (one of the nine ROI categories).",
            {
                "category": {"type": "string", "enum": ROI_CATEGORIES},
                "title": {"type": "string"},
                "description": {"type": "string"},
                "target": {"type": "string", "description": "url, keyword cluster, or proposed page path"},
                "estimated_impact": {"type": "number", "description": "0..1 ROI score"},
                "effort": {"type": "number", "description": "0..1"},
            },
            ["category", "title", "target"],
        ),
        t(
            "propose_action",
            "Propose a concrete action. The system applies safety gates: it is "
            "queued for approval or executed within limits, never without a backup.",
            {
                "action_type": {
                    "type": "string",
                    "enum": [
                        "optimize_page",
                        "draft_article",
                        "create_page",
                        "schema",
                        "internal_link",
                        "send_outreach",
                        "submit_sitemap",
                    ],
                },
                "target": {"type": "string"},
                "reason": {"type": "string"},
                "expected": {"type": "string"},
                "params": {"type": "object"},
            },
            ["action_type", "target", "reason"],
        ),
        t(
            "finish",
            "End the cycle with a summary, the NEW plan for next cycle, and learnings.",
            {
                "summary": {"type": "string"},
                "plan": {"type": "string"},
                "learnings": {"type": "string"},
            },
            ["summary", "plan"],
        ),
    ]


def _web_search_tool() -> list[dict]:
    # Server-side web search (Opus 4.8). Lets the brain study competitors/SERP.
    return [{"type": "web_search_20260209", "name": "web_search", "max_uses": 5}]


# --------------------------------------------------------------------------- brain
class GrowthBrain:
    def __init__(self):
        self.session = get_session()
        self.cycle_id = uuid.uuid4().hex[:12]
        self._finished: dict | None = None

    # --- sensors -----------------------------------------------------------
    def _rank_trends(self) -> list[dict]:
        from .models import Keyword

        rows = (
            self.session.query(Keyword)
            .order_by(Keyword.priority_score.desc())
            .limit(50)
            .all()
        )
        return [
            {
                "keyword": k.keyword,
                "last_rank": k.last_rank,
                "search_volume": k.search_volume,
                "priority_score": k.priority_score,
            }
            for k in rows
        ]

    def _technical_issues(self) -> list[dict]:
        from .models import TechnicalAudit

        rows = (
            self.session.query(TechnicalAudit)
            .order_by(TechnicalAudit.timestamp.desc())
            .limit(20)
            .all()
        )
        return [{"url": a.url, "score": a.technical_score, "fixes": a.fix_list} for a in rows]

    def _keyword_opps(self) -> list[dict]:
        from .models import Keyword

        rows = (
            self.session.query(Keyword)
            .filter(Keyword.last_rank.isnot(None))
            .order_by(Keyword.priority_score.desc())
            .limit(50)
            .all()
        )
        return [
            {
                "keyword": k.keyword,
                "volume": k.search_volume,
                "difficulty": k.keyword_difficulty,
                "rank": k.last_rank,
            }
            for k in rows
        ]

    def _gsc(self) -> list[dict]:
        try:
            from .integrations.search_console import SearchConsole

            sc = SearchConsole()
            if not sc.enabled:
                return [{"note": "GSC not configured"}]
            return sc.search_analytics()[:100]
        except Exception as exc:
            return [{"error": str(exc)}]

    def _goals(self) -> list[dict]:
        from .models import Goal

        rows = self.session.query(Goal).all()
        return [
            {
                "keyword": g.keyword,
                "target_position": g.target_position,
                "current_position": g.current_position,
                "achieved": g.achieved,
            }
            for g in rows
        ]

    def _memory(self) -> list[dict]:
        from .models import CycleMemory

        rows = (
            self.session.query(CycleMemory)
            .order_by(CycleMemory.ts.desc())
            .limit(5)
            .all()
        )
        return [{"ts": str(m.ts), "summary": m.summary, "plan": m.plan, "learnings": m.learnings} for m in rows]

    # --- actions -----------------------------------------------------------
    def _record_opportunity(self, inp: dict) -> dict:
        from .models import Opportunity

        opp = Opportunity(
            category=inp.get("category"),
            title=inp.get("title"),
            description=inp.get("description"),
            target=inp.get("target"),
            estimated_impact=float(inp.get("estimated_impact", 0.0) or 0.0),
            effort=float(inp.get("effort", 0.0) or 0.0),
            status="open",
            evidence=inp.get("evidence", {}),
        )
        self.session.add(opp)
        self.session.commit()
        return {"recorded": True, "opportunity_id": opp.id}

    def _propose_action(self, inp: dict) -> dict:
        from .models import ActionLog

        action_type = inp.get("action_type")
        target = inp.get("target", "")
        decision, reason = safety.decide_execution(self.session, action_type, target)

        # A change action with no verified backup is forbidden.
        backup_id = self._latest_verified_backup_id()
        if decision == "execute" and safety.backup_required_and_missing(action_type, backup_id):
            decision, reason = "queue", "no verified backup yet — queued until Phase 1 backup exists"

        status = {"execute": "executed", "queue": "proposed", "block": "skipped"}[decision]
        result: dict = {"decision": decision, "reason": reason}

        if decision == "execute":
            try:
                result["output"] = self._execute_action(action_type, inp, backup_id)
            except Exception as exc:
                logger.exception("action %s failed", action_type)
                status, result["error"] = "failed", str(exc)

        log = ActionLog(
            cycle_id=self.cycle_id,
            action_type=action_type,
            target=target,
            reason=inp.get("reason", "") + f" | safety: {reason}",
            params=inp.get("params", {}),
            expected=inp.get("expected", ""),
            status=status,
            result=result,
            backup_id=backup_id,
        )
        self.session.add(log)
        self.session.commit()
        return {"action_id": log.id, "status": status, "reason": reason}

    def _execute_action(self, action_type: str, inp: dict, backup_id: int | None) -> dict:
        """Execute only the safe-to-implement actions here; the rest stay queued."""
        if action_type == "draft_article":
            from .content_engine import ContentEngine

            ce = ContentEngine()
            kw = inp.get("target", "")
            outline = ce.generate_outline(kw)
            links = ce.internal_link_suggestions(kw, limit=5)
            article = ce.generate_article(kw, outline, links)
            path = ce.save_markdown(article["title"], article["body_html"], f"{kw}.md")
            ce.store_content_draft(kw, article["title"], article["body_html"], {"cycle": self.cycle_id}, url=path)
            return {"drafted": True, "path": path}
        if action_type == "submit_sitemap":
            from .integrations.search_console import SearchConsole

            return {"submitted": SearchConsole().submit_sitemap(inp.get("target", ""))}
        # create_page / optimize_page / schema / internal_link / send_outreach / ads
        # touch production or send outward → require the Operator + approval flow.
        return {"queued_for_operator": True, "note": "deferred to Server Operator with backup"}

    def _latest_verified_backup_id(self) -> int | None:
        try:
            from .models import Backup

            row = (
                self.session.query(Backup)
                .filter(Backup.verified.is_(True))
                .order_by(Backup.ts.desc())
                .first()
            )
            return row.id if row else None
        except Exception:
            return None

    def _finish(self, inp: dict) -> dict:
        from .models import CycleMemory

        mem = CycleMemory(
            cycle_id=self.cycle_id,
            summary=inp.get("summary", ""),
            plan=inp.get("plan", ""),
            learnings=inp.get("learnings", ""),
            metrics={},
        )
        self.session.add(mem)
        self.session.commit()
        self._finished = inp
        return {"finished": True}

    # --- dispatch ----------------------------------------------------------
    def _execute_tool(self, name: str, inp: dict):
        dispatch = {
            "get_rank_trends": lambda: self._rank_trends(),
            "get_technical_issues": lambda: self._technical_issues(),
            "get_keyword_opportunities": lambda: self._keyword_opps(),
            "get_search_console_data": lambda: self._gsc(),
            "get_goals_progress": lambda: self._goals(),
            "get_recent_memory": lambda: self._memory(),
            "record_opportunity": lambda: self._record_opportunity(inp),
            "propose_action": lambda: self._propose_action(inp),
            "finish": lambda: self._finish(inp),
        }
        if name not in dispatch:
            return {"error": f"unknown tool {name}"}
        return dispatch[name]()

    # --- entry point -------------------------------------------------------
    def run_cycle(self) -> dict:
        if safety.emergency_stop_active():
            logger.warning("emergency_stop active — brain cycle aborted")
            return {"cycle_id": self.cycle_id, "aborted": "emergency_stop"}

        user = (
            f"Cycle {self.cycle_id} for {settings.base_site_url} "
            f"(autonomy={settings.autonomy_level}). Sense the current state, discover "
            "fresh opportunities across the nine ROI categories, propose a prioritised "
            "set of actions for this cycle, then call finish with a new plan and learnings."
        )
        result = agentic_loop(
            SYSTEM_PROMPT,
            user,
            tools=_tool_defs(),
            tool_executor=self._execute_tool,
            extra_tools=_web_search_tool(),
        )
        return {
            "cycle_id": self.cycle_id,
            "stop_reason": result.get("stop_reason"),
            "tool_calls": len(result.get("tool_calls", [])),
            "finished": self._finished,
            "final_text": result.get("text", ""),
        }
