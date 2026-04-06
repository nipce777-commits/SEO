from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    Float,
    JSON,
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
    metadata = Column(JSON, default={})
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
