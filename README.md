# SEO Bot

A Python implementation of a modular SEO automation system with crawling, technical auditing, keyword analysis, content generation, outreach, rank tracking, and Airflow orchestration.

## Setup

1. Copy `.env.example` to `.env` and set values.
2. Install dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
3. Initialize Playwright browsers:
   ```bash
   playwright install
   ```
4. Create the database tables:
   ```bash
   python scripts/init_db.py
   ```

## Running

- Local execution:
  ```bash
  python -m seo_bot.orchestrator
  ```

- FastAPI dashboard:
  ```bash
  uvicorn seo_bot.dashboard:app --reload --host 0.0.0.0 --port 8000
  ```

- Airflow:
  ```bash
  docker compose up
  ```

## Project layout

- `seo_bot/config.py` — environment and settings
- `seo_bot/db.py` — SQLAlchemy engine and session
- `seo_bot/models.py` — PostgreSQL table models
- `seo_bot/utils.py` — utility helpers and OpenAI wrapper
- `seo_bot/crawler.py` — website crawler + Playwright fallback
- `seo_bot/auditor.py` — technical SEO auditing
- `seo_bot/keyword_analyzer.py` — keyword discovery and scoring
- `seo_bot/content_engine.py` — content generation and WordPress publishing
- `seo_bot/link_builder.py` — backlink outreach and email automation
- `seo_bot/rank_tracker.py` — SERP tracking and alerting
- `seo_bot/orchestrator.py` — daily workflow coordination
- `airflow/dags/seo_pipeline.py` — Airflow DAG definitions
- `scripts/init_db.py` — database bootstrap
