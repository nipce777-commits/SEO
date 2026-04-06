import logging
from datetime import datetime
import redis
from .config import settings
from .crawler import SiteCrawler
from .auditor import TechnicalAuditor
from .keyword_analyzer import KeywordAnalyzer
from .content_engine import ContentEngine
from .link_builder import LinkBuilder
from .rank_tracker import RankTracker
from .db import engine
from .models import Base, Keyword

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def _redis_client():
    try:
        return redis.from_url(settings.redis_url)
    except Exception:
        return None


def _emergency_stop_active() -> bool:
    client = _redis_client()
    if not client:
        return False
    return client.get("emergency_stop") == b"true"


def init_database():
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created")


def run_crawler():
    if _emergency_stop_active():
        logger.warning("Emergency stop active: crawler skipped")
        return
    base_url = settings.base_site_url
    if not base_url:
        raise RuntimeError("BASE_SITE_URL is not set")
    crawler = SiteCrawler(base_url=base_url, max_depth=3)
    crawler.crawl_site()
    logger.info("Site crawl complete")


def run_competitor_crawl(competitor_urls: list[str]):
    if _emergency_stop_active():
        logger.warning("Emergency stop active: competitor crawl skipped")
        return
    crawler = SiteCrawler(base_url=settings.base_site_url or "https://example.com", max_depth=1)
    crawler.crawl_competitors(competitor_urls)
    logger.info("Competitor backlink crawl complete")


def run_technical_audit():
    if _emergency_stop_active():
        logger.warning("Emergency stop active: technical audit skipped")
        return
    auditor = TechnicalAuditor()
    audits = auditor.audit_all_pages(limit=20)
    logger.info("Technical audit complete with %s pages", len(audits))
    return audits


def run_keyword_analysis():
    if _emergency_stop_active():
        logger.warning("Emergency stop active: keyword analysis skipped")
        return
    analyzer = KeywordAnalyzer()
    seed_terms = ["seo automation", "content marketing", "technical seo"]
    analyzer.discover_keywords(seed_terms)
    logger.info("Keyword analysis complete")


def run_content_generation():
    if _emergency_stop_active():
        logger.warning("Emergency stop active: content generation skipped")
        return
    generator = ContentEngine()
    session = generator.session
    high_priority = (
        session.query(Keyword)
        .filter(Keyword.priority_score >= 0.75)
        .order_by(Keyword.priority_score.desc())
        .limit(3)
        .all()
    )
    for keyword_record in high_priority:
        internal_links = generator.internal_link_suggestions(keyword_record.keyword, limit=5)
        outline = generator.generate_outline(keyword_record.keyword)
        article = generator.generate_article(keyword_record.keyword, outline, internal_links)
        metadata = {"keyword": keyword_record.keyword, "created_at": datetime.utcnow().isoformat()}
        try:
            if settings.wordpress_url:
                published = generator.publish_to_wordpress(article["title"], article["body_html"])
                article_url = published.get("link", "")
            else:
                article_url = generator.save_markdown(article["title"], article["body_html"], f"{keyword_record.keyword}.md")
            generator.store_content_draft(keyword_record.keyword, article["title"], article["body_html"], metadata, url=article_url)
            generator.embed_content(article["body_html"], metadata)
            logger.info("Generated content for %s", keyword_record.keyword)
        except Exception:
            logger.exception("Content generation failed for %s", keyword_record.keyword)


def run_link_builder():
    if _emergency_stop_active():
        logger.warning("Emergency stop active: link building skipped")
        return
    builder = LinkBuilder()
    niche = "SEO automation"
    queries = ["write for us", "guest post", "resources", "link to us"]
    targets = builder.search_targets(niche, queries)
    candidates = builder.filter_targets(targets)
    for candidate in candidates[:5]:
        email = builder.generate_email(candidate["target_url"], niche)
        contact_email = candidate["contact_email"] or settings.smtp_user
        try:
            builder.send_email(contact_email, email["subject"], email["body"])
            builder.record_outreach(candidate["target_url"], candidate["domain_authority"], contact_email, email["subject"])
            logger.info("Sent outreach to %s", candidate["target_url"])
        except Exception:
            logger.exception("Outreach failed for %s", candidate["target_url"])


def run_rank_tracking():
    if _emergency_stop_active():
        logger.warning("Emergency stop active: rank tracking skipped")
        return
    tracker = RankTracker()
    session = tracker.session
    keywords = session.query(Keyword).order_by(Keyword.priority_score.desc()).limit(50).all()
    for keyword_record in keywords:
        tracker.update_rank_history(keyword_record)
    tracker.alert_rank_drop()
    logger.info("Rank tracking analysis complete")


def run_daily_report():
    logger.info("Daily report process starting")
    run_crawler()
    run_keyword_analysis()
    run_rank_tracking()
    logger.info("Daily report complete")


if __name__ == "__main__":
    init_database()
    run_crawler()
    run_keyword_analysis()
    run_content_generation()
    run_link_builder()
    run_rank_tracking()
