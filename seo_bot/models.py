from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class UrlRecord(Base):
    __tablename__ = "urls"

    id = Column(Integer, primary_key=True)
    url = Column(Text, unique=True, nullable=False)
    depth = Column(Integer, default=0)
    status_code = Column(Integer)
    last_crawled = Column(DateTime)
    content_hash = Column(String(128))
    internal_links = Column(JSON, default=list)
    is_internal = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Backlink(Base):
    __tablename__ = "backlinks"

    id = Column(Integer, primary_key=True)
    source_url = Column(Text, nullable=False)
    target_url = Column(Text, nullable=False)
    anchor_text = Column(Text)
    domain_authority = Column(Integer)
    first_seen = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime)
    is_follow = Column(Boolean, default=True)


class InternalLinkGraph(Base):
    __tablename__ = "internal_link_graph"

    id = Column(Integer, primary_key=True)
    from_url = Column(Text, nullable=False)
    to_url = Column(Text, nullable=False)
    nofollow = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Keyword(Base):
    __tablename__ = "keywords"

    id = Column(Integer, primary_key=True)
    keyword = Column(Text, unique=True, nullable=False)
    search_volume = Column(Integer, default=0)
    keyword_difficulty = Column(Float, default=0.0)
    ctr_estimate = Column(Float, default=0.0)
    trend = Column(Float, default=0.0)
    priority_score = Column(Float, default=0.0)
    topic_cluster = Column(String(255))
    last_rank = Column(Integer)
    last_checked = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)


class OutreachTarget(Base):
    __tablename__ = "outreach_targets"

    id = Column(Integer, primary_key=True)
    target_url = Column(Text, nullable=False)
    domain_authority = Column(Integer, default=0)
    contact_email = Column(String(255))
    email_template_used = Column(String(255))
    status = Column(String(64), default="pending")
    sent_at = Column(DateTime)
    opened_at = Column(DateTime)
    follow_up_count = Column(Integer, default=0)
    last_response = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class ContentDraft(Base):
    __tablename__ = "content_drafts"

    id = Column(Integer, primary_key=True)
    keyword = Column(Text, nullable=False)
    url = Column(Text)
    title = Column(Text)
    body_html = Column(Text)
    summary = Column(Text)
    # NOTE: "metadata" is a reserved attribute on SQLAlchemy's declarative base,
    # so the Python attribute is renamed while keeping the DB column name.
    draft_metadata = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


class TechnicalAudit(Base):
    __tablename__ = "technical_audit_history"

    id = Column(Integer, primary_key=True)
    url = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    score_fcp = Column(Float)
    score_lcp = Column(Float)
    mobile_friendly = Column(Boolean)
    redirect_chain_length = Column(Integer)
    num_404s = Column(Integer)
    structured_data_valid = Column(Boolean)
    technical_score = Column(Float)
    fix_list = Column(JSON, default=list)


class RankHistory(Base):
    __tablename__ = "rank_history"

    id = Column(Integer, primary_key=True)
    keyword_id = Column(Integer, nullable=False)
    check_date = Column(DateTime, default=datetime.utcnow)
    position = Column(Integer)
    url_ranking = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


# --------------------------------------------------------------------------
# Growth Operator tables (the "brain" + memory + safety audit)
# --------------------------------------------------------------------------


class Opportunity(Base):
    """A growth opportunity discovered by the brain (one of the 9 ROI categories)."""

    __tablename__ = "opportunities"

    id = Column(Integer, primary_key=True)
    category = Column(String(64))  # quick_win|long_tail|missing_page|competitor_gap|
    #                                multilingual|authority|technical|ctr|conversion_aware
    title = Column(Text, nullable=False)
    description = Column(Text)
    target = Column(Text)  # url, keyword cluster, or proposed page path
    estimated_impact = Column(Float, default=0.0)  # 0..1 ROI score
    effort = Column(Float, default=0.0)  # 0..1
    status = Column(String(32), default="open")  # open|planned|in_progress|done|dropped
    evidence = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class ActionLog(Base):
    """Every action the operator takes/proposes, for audit + rank<->action learning."""

    __tablename__ = "action_log"

    id = Column(Integer, primary_key=True)
    cycle_id = Column(String(64))
    ts = Column(DateTime, default=datetime.utcnow)
    action_type = Column(String(64))  # optimize_page|draft_article|create_page|schema|
    #                                   internal_link|send_outreach|submit_sitemap|ads_adjust
    target = Column(Text)  # url / keyword / page path
    reason = Column(Text)  # why the brain chose this
    params = Column(JSON, default=dict)
    expected = Column(Text)  # what is expected to happen
    status = Column(String(32), default="proposed")  # proposed|approved|executed|skipped|failed
    result = Column(JSON, default=dict)
    backup_id = Column(Integer)  # FK-ish to Backup.id, the safety snapshot taken before
    rollback_ref = Column(Text)  # how to undo this change
    approved_by = Column(String(64))
    deployed_at = Column(DateTime)
    outcome = Column(Text)  # what actually happened post-deploy / in Google later


class CycleMemory(Base):
    """Summary of each operator cycle: what was decided, what changed, what was learned."""

    __tablename__ = "cycle_memory"

    id = Column(Integer, primary_key=True)
    cycle_id = Column(String(64), unique=True)
    ts = Column(DateTime, default=datetime.utcnow)
    summary = Column(Text)
    plan = Column(Text)  # the new plan/strategy for next cycle
    metrics = Column(JSON, default=dict)
    learnings = Column(Text)


class Goal(Base):
    """A ranking goal the operator works toward ('until we win ranking')."""

    __tablename__ = "goals"

    id = Column(Integer, primary_key=True)
    keyword = Column(Text, nullable=False)
    target_position = Column(Integer, default=3)
    current_position = Column(Integer)
    achieved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class Backup(Base):
    """A snapshot taken before a change, with a verified restore + rollback reference."""

    __tablename__ = "backups"

    id = Column(Integer, primary_key=True)
    ts = Column(DateTime, default=datetime.utcnow)
    label = Column(String(128))
    kind = Column(String(32))  # filesystem|database|config|full
    location = Column(Text)  # path/manifest of the backup artifact
    manifest = Column(JSON, default=dict)
    verified = Column(Boolean, default=False)  # restore-tested?
    restore_command = Column(Text)
    size_bytes = Column(Integer)
