from fastapi import FastAPI, HTTPException
from .db import get_session
from .models import (
    ActionLog,
    Backup,
    Goal,
    Keyword,
    Opportunity,
    OutreachTarget,
    RankHistory,
    TechnicalAudit,
)

app = FastAPI(title="StadioGo Growth Operator Dashboard")


@app.get("/keywords")
def list_keywords():
    session = get_session()
    keywords = session.query(Keyword).order_by(Keyword.priority_score.desc()).limit(100).all()
    return [
        {
            "keyword": k.keyword,
            "search_volume": k.search_volume,
            "priority_score": k.priority_score,
            "last_rank": k.last_rank,
            "last_checked": k.last_checked.isoformat() if k.last_checked else None,
        }
        for k in keywords
    ]


@app.get("/rank-history/{keyword_id}")
def rank_history(keyword_id: int):
    session = get_session()
    history = session.query(RankHistory).filter(RankHistory.keyword_id == keyword_id).order_by(RankHistory.check_date.desc()).all()
    if not history:
        raise HTTPException(status_code=404, detail="No rank history found")
    return [
        {"date": r.check_date.isoformat(), "position": r.position, "url": r.url_ranking}
        for r in history
    ]


@app.get("/technical-audits")
def technical_audits():
    session = get_session()
    audits = session.query(TechnicalAudit).order_by(TechnicalAudit.timestamp.desc()).limit(50).all()
    return [
        {
            "url": a.url,
            "timestamp": a.timestamp.isoformat(),
            "technical_score": a.technical_score,
            "fix_list": a.fix_list,
        }
        for a in audits
    ]


@app.get("/outreach-targets")
def outreach_targets():
    session = get_session()
    targets = session.query(OutreachTarget).order_by(OutreachTarget.sent_at.desc()).limit(50).all()
    return [
        {
            "target_url": t.target_url,
            "status": t.status,
            "sent_at": t.sent_at.isoformat() if t.sent_at else None,
            "opened_at": t.opened_at.isoformat() if t.opened_at else None,
            "follow_up_count": t.follow_up_count,
        }
        for t in targets
    ]


@app.get("/opportunities")
def opportunities():
    session = get_session()
    rows = (
        session.query(Opportunity)
        .order_by(Opportunity.estimated_impact.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": o.id,
            "category": o.category,
            "title": o.title,
            "target": o.target,
            "estimated_impact": o.estimated_impact,
            "effort": o.effort,
            "status": o.status,
        }
        for o in rows
    ]


@app.get("/action-log")
def action_log():
    session = get_session()
    rows = session.query(ActionLog).order_by(ActionLog.ts.desc()).limit(200).all()
    return [
        {
            "id": a.id,
            "cycle_id": a.cycle_id,
            "ts": a.ts.isoformat() if a.ts else None,
            "action_type": a.action_type,
            "target": a.target,
            "status": a.status,
            "reason": a.reason,
            "outcome": a.outcome,
        }
        for a in rows
    ]


@app.get("/pending-approvals")
def pending_approvals():
    session = get_session()
    rows = (
        session.query(ActionLog)
        .filter(ActionLog.status == "proposed")
        .order_by(ActionLog.ts.desc())
        .all()
    )
    return [
        {
            "id": a.id,
            "action_type": a.action_type,
            "target": a.target,
            "reason": a.reason,
            "expected": a.expected,
            "params": a.params,
        }
        for a in rows
    ]


@app.post("/approve/{action_id}")
def approve_action(action_id: int):
    session = get_session()
    action = session.query(ActionLog).filter(ActionLog.id == action_id).one_or_none()
    if not action:
        raise HTTPException(status_code=404, detail="action not found")
    action.status = "approved"
    action.approved_by = "dashboard"
    session.commit()
    return {"id": action.id, "status": action.status}


@app.get("/goals")
def goals():
    session = get_session()
    rows = session.query(Goal).all()
    return [
        {
            "keyword": g.keyword,
            "target_position": g.target_position,
            "current_position": g.current_position,
            "achieved": g.achieved,
        }
        for g in rows
    ]


@app.get("/backups")
def backups():
    session = get_session()
    rows = session.query(Backup).order_by(Backup.ts.desc()).limit(50).all()
    return [
        {
            "id": b.id,
            "ts": b.ts.isoformat() if b.ts else None,
            "label": b.label,
            "kind": b.kind,
            "location": b.location,
            "verified": b.verified,
        }
        for b in rows
    ]
