import time
import logging
import random
import urllib.robotparser
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse
from sqlalchemy.exc import IntegrityError
from scrapy import Spider
from scrapy.crawler import CrawlerProcess
from scrapy.http import Request
from playwright.sync_api import sync_playwright
from .db import get_session
from .models import UrlRecord, Backlink, InternalLinkGraph
from .utils import (
    fetch_page,
    extract_links,
    normalize_url,
    random_user_agent,
    content_hash,
)

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SiteSpider(Spider):
    name = "seo_spider"

    def __init__(self, start_url: str, max_depth: int = 2, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_urls = [start_url]
        self.max_depth = max_depth
        self.visited = set()

    def parse(self, response):
        depth = response.meta.get("depth", 0)
        url = response.url
        self.visited.add(url)
        links = extract_links(response.text, url)
        for link in links:
            if link not in self.visited and depth + 1 <= self.max_depth:
                yield Request(url=link, callback=self.parse, meta={"depth": depth + 1})


def run_scrapy_spider(start_url: str, max_depth: int = 2) -> None:
    process = CrawlerProcess(settings={
        "USER_AGENT": random_user_agent(),
        "LOG_ENABLED": False,
    })
    process.crawl(SiteSpider, start_url=start_url, max_depth=max_depth)
    process.start()


class SiteCrawler:
    def __init__(self, base_url: str, max_depth: int = 3):
        self.base_url = normalize_url(base_url)
        self.max_depth = max_depth
        self.visited = set()
        self.session = get_session()
        self.robot_parser = self._load_robots()

    def _load_robots(self) -> urllib.robotparser.RobotFileParser:
        parser = urllib.robotparser.RobotFileParser()
        parsed = urlparse(self.base_url)
        parser.set_url(f"{parsed.scheme}://{parsed.netloc}/robots.txt")
        try:
            parser.read()
        except Exception:
            logger.warning("Failed to load robots.txt for %s", self.base_url)
        return parser

    def is_internal(self, url: str) -> bool:
        return urlparse(self.base_url).netloc == urlparse(url).netloc

    def allowed_by_robots(self, url: str) -> bool:
        try:
            return self.robot_parser.can_fetch(random_user_agent(), url)
        except Exception:
            return True

    def save_url(self, url: str, status_code: int, links: list[str], depth: int, html_content: str):
        try:
            existing = self.session.query(UrlRecord).filter(UrlRecord.url == url).one_or_none()
            record_args = {
                "url": url,
                "status_code": status_code,
                "internal_links": links,
                "content_hash": content_hash(html_content),
                "last_crawled": datetime.utcnow(),
                "depth": depth,
                "is_internal": self.is_internal(url),
            }
            if existing:
                for key, value in record_args.items():
                    setattr(existing, key, value)
            else:
                self.session.add(UrlRecord(**record_args))
            self.session.commit()
        except IntegrityError:
            self.session.rollback()

    def save_internal_links(self, from_url: str, links: list[str]):
        for link in links:
            if not self.session.query(InternalLinkGraph).filter(
                InternalLinkGraph.from_url == from_url,
                InternalLinkGraph.to_url == link,
            ).one_or_none():
                self.session.add(InternalLinkGraph(from_url=from_url, to_url=link, nofollow=False))
        self.session.commit()

    def crawl_url(self, url: str, depth: int = 0):
        if url in self.visited or depth > self.max_depth:
            return
        if not self.allowed_by_robots(url):
            logger.debug("Blocked by robots.txt: %s", url)
            return
        self.visited.add(url)
        html, status_code = fetch_page(url)
        if not html or status_code >= 500:
            html = self.render_with_playwright(url) or html
            status_code = status_code or 0
        if not html:
            logger.debug("No HTML retrieved for %s", url)
            return
        links = extract_links(html, url)
        self.save_url(url, status_code, links, depth, html)
        self.save_internal_links(url, [link for link in links if self.is_internal(link)])

        time.sleep(1 + random.random())
        for link in links:
            if self.is_internal(link):
                self.crawl_url(link, depth + 1)

    def crawl_site(self):
        self.crawl_url(self.base_url, depth=0)

    def crawl_competitors(self, competitor_urls: list[str]):
        for target in competitor_urls:
            html, status_code = fetch_page(target)
            if not html:
                html = self.render_with_playwright(target) or ""
            links = extract_links(html, target)
            for link in links:
                if not self.is_internal(link):
                    anchor_text = ""
                    self.session.add(Backlink(
                        source_url=target,
                        target_url=link,
                        anchor_text=anchor_text,
                        domain_authority=0,
                    ))
            self.session.commit()

    def render_with_playwright(self, url: str) -> Optional[str]:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page(user_agent=random_user_agent())
                page.goto(url, wait_until="networkidle", timeout=30000)
                content = page.content()
                browser.close()
                return content
        except Exception:
            return None
