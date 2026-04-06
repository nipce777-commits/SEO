from fastapi import FastAPI, HTTPException
from .db import get_session
from .models import Keyword, RankHistory, TechnicalAudit, OutreachTarget

app = FastAPI(title="SEO Bot Dashboard")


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
