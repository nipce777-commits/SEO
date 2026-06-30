# StadioGo Autonomous SEO/Growth Operator

An autonomous SEO/Growth Operator for **stadiogo.com** (football stadium ticket
sales). The brain is **Claude Opus 4.8** (tool-use agentic loop); the hands are a
safety-gated **Server Operator**. It works like a Formula 1 pit wall — read the
telemetry, find where we lose, study rivals, invent new strategies, test, measure,
learn, and keep going — not a fixed daily checklist.

> **Backup-first is a hard rule.** No change is applied before a full, *restore-
> verified* backup with an automated rollback exists. This is enforced in code.

## Architecture

- **Growth Brain** (`seo_bot/growth_brain.py`) — Claude decides strategy each
  cycle: discovers opportunities across nine ROI categories (quick wins, long-tail,
  missing pages, competitor gaps, multilingual, authority, technical, CTR,
  conversion-aware), proposes a prioritised set of actions, and learns from results.
- **Server Operator** (`seo_bot/operator/`) — the only component that touches the
  server (local or SSH). Phase 1 (`operator/safety/`) runs discovery + full backup +
  restore-verify + rollback before anything else.
- **Safety gates** (`seo_bot/safety.py`) — kill-switch, daily limits, do-not-touch
  list (checkout / NOWPayments / search / language-currency are never modified),
  and autonomy levels: `propose` (queue for approval) → `assisted` → `autonomous`.
- **Telemetry** — `crawler`, `auditor`, `keyword_analyzer`, `rank_tracker`, and
  Google Search Console (`integrations/search_console.py`); Google Ads is a later phase.

## Deploy (one-time bootstrap on the server)

The Operator runs **on the server** and reaches Claude via outbound HTTPS — no
inbound ports, no VPN/tunnel needed. The only manual step is one bootstrap command:

```bash
ANTHROPIC_API_KEY=sk-ant-... \
GSC_CREDENTIALS_JSON=/opt/stadiogo/gsc.json \
bash deploy/bootstrap.sh
```

This clones the repo, installs deps, creates tables, runs **Phase 1** (discovery +
verified backup + rollback — refusing to continue if restore can't be verified),
and installs a daily systemd timer. After that the Operator runs autonomously.

## Manual / local commands

```bash
python -m scripts.operator_cli init-db       # create tables
python -m scripts.operator_cli foundation    # Phase 1: discovery + verified backup + rollback
python -m scripts.operator_cli cycle         # one adaptive cycle (measure -> strategize -> gated act -> learn)
python -m scripts.operator_cli loop          # heartbeat: repeat cycles (brain re-strategises each time)
uvicorn seo_bot.dashboard:app --port 8000    # dashboard: opportunities, action log, approvals, goals, backups
```

## Project layout

- `seo_bot/config.py` — settings (Claude, GSC, server, autonomy, limits, do-not-touch)
- `seo_bot/llm.py` — Claude Opus 4.8 wrapper (`claude_chat`, `agentic_loop`)
- `seo_bot/growth_brain.py` — strategic engine (9 ROI categories, opportunities, learning)
- `seo_bot/safety.py` — kill-switch, limits, do-not-touch, autonomy gating, backup gate
- `seo_bot/operator/server.py` — guarded server access (local/SSH, atomic writes)
- `seo_bot/operator/safety/foundation.py` — Phase 1: discovery, backup, restore-verify, rollback
- `seo_bot/integrations/search_console.py` — Google Search Console telemetry + manual-action monitor
- `seo_bot/integrations/google_ads.py` — Google Ads / Keyword Planner (read-first, later phase)
- `seo_bot/models.py` — tables incl. `Opportunity`, `ActionLog`, `CycleMemory`, `Goal`, `Backup`
- `seo_bot/orchestrator.py` — cycle: measure → strategize → gated act → learn
- `seo_bot/{crawler,auditor,keyword_analyzer,content_engine,link_builder,rank_tracker}.py` — telemetry + content
- `seo_bot/dashboard.py` — FastAPI: opportunities, action log, pending approvals, goals, backups
- `airflow/dags/seo_pipeline.py` — daily DAG (… → rank_tracking → growth_brain → learning)
- `deploy/` — bootstrap.sh + systemd service/timer
- `scripts/operator_cli.py` — operator entrypoint; `scripts/init_db.py` — table bootstrap

## Notes

- Claude has no embeddings API; Qdrant dedup embeddings stay on a separate provider
  (`openai` extra, optional). The brain/content generation use Claude.
- Verification: `python scripts/syntax_check.py` (no deps needed).
