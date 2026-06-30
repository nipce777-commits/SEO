#!/usr/bin/env bash
#
# StadioGo Growth Operator — one-time bootstrap (run ONCE on the server 192.168.77.50).
#
# This is the ONLY manual step. After this, the Operator runs autonomously:
# discovery, verified backup, rollback, gated changes, deploy, monitoring.
#
# What it does:
#   1. Clones/updates this repo.
#   2. Writes .env from your provided secrets (ANTHROPIC_API_KEY, GSC, ...).
#   3. Creates the database tables.
#   4. Runs Phase 1 (discovery + full backup + restore-verify + rollback).
#      It REFUSES to continue if the backup cannot be restore-verified.
#   5. Installs a systemd timer that runs one adaptive cycle per day.
#
# Usage:
#   ANTHROPIC_API_KEY=sk-ant-... \
#   GSC_CREDENTIALS_JSON=/opt/stadiogo/gsc.json \
#   bash deploy/bootstrap.sh
#
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/nipce777-commits/seo.git}"
APP_DIR="${APP_DIR:-/opt/stadiogo-operator}"
BRANCH="${BRANCH:-claude/stadiogo-seo-ranking-fbsudi}"

echo "==> Installing Operator into ${APP_DIR}"
if [ ! -d "${APP_DIR}/.git" ]; then
  git clone --branch "${BRANCH}" "${REPO_URL}" "${APP_DIR}"
else
  git -C "${APP_DIR}" fetch origin "${BRANCH}" && git -C "${APP_DIR}" checkout "${BRANCH}" && git -C "${APP_DIR}" pull
fi
cd "${APP_DIR}"

echo "==> Python venv + dependencies"
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "==> Writing .env"
cat > .env <<ENV
ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY:-}
CLAUDE_MODEL=${CLAUDE_MODEL:-claude-opus-4-8}
DATABASE_URL=${DATABASE_URL:-postgresql://seo_user:seo_pass@localhost:5432/seo_db}
REDIS_URL=${REDIS_URL:-redis://localhost:6379/0}
QDRANT_URL=${QDRANT_URL:-http://localhost:6333}
BASE_SITE_URL=${BASE_SITE_URL:-https://stadiogo.com}
GSC_CREDENTIALS_JSON=${GSC_CREDENTIALS_JSON:-}
GSC_SITE_URL=${GSC_SITE_URL:-https://stadiogo.com/}
OPERATOR_MODE=${OPERATOR_MODE:-local}
SERVER_HOST=${SERVER_HOST:-192.168.77.50}
BACKUP_DIR=${BACKUP_DIR:-/var/backups/stadiogo-operator}
AUTONOMY_LEVEL=${AUTONOMY_LEVEL:-propose}
REQUIRE_BACKUP_BEFORE_CHANGE=true
ENV

echo "==> Creating database tables"
python -m scripts.operator_cli init-db

echo "==> Phase 1: discovery + verified backup + rollback (no site changes)"
python -m scripts.operator_cli foundation

echo "==> Installing daily systemd timer"
sudo cp deploy/stadiogo-operator.service /etc/systemd/system/stadiogo-operator.service
sudo cp deploy/stadiogo-operator.timer /etc/systemd/system/stadiogo-operator.timer
sudo sed -i "s#__APP_DIR__#${APP_DIR}#g" /etc/systemd/system/stadiogo-operator.service
sudo systemctl daemon-reload
sudo systemctl enable --now stadiogo-operator.timer

echo "==> Bootstrap complete. The Operator now runs one adaptive cycle per day."
echo "    Inspect with: systemctl status stadiogo-operator.timer"
