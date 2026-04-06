import json
import logging
import subprocess
from datetime import datetime
from urllib.parse import urlparse
import requests
from sqlalchemy.exc import SQLAlchemyError
from .db import get_session
from .models import TechnicalAudit, UrlRecord
from .utils import fetch_page, get_robots_rules, normalize_url

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class TechnicalAuditor:
    def __init__(self):
        self.session = get_session()

    def check_redirects(self, url: str) -> int:
        try:
            response = requests.head(url, allow_redirects=True, timeout=20)
            return len(response.history)
        except requests.RequestException:
            return 0

    def check_sitemap(self, url: str) -> bool:
        parsed = urlparse(url)
        sitemap_url = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
        text, status = fetch_page(sitemap_url)
        return status == 200 and "xml" in (text or "").lower()

    def check_robots(self, url: str) -> bool:
        rules = get_robots_rules(url)
        return rules is not None and "User-agent" in rules

    def validate_structured_data(self, html: str) -> bool:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        scripts = soup.find_all("script", type="application/ld+json")
        return len(scripts) > 0

    def detect_404_links(self, html: str, base_url: str) -> int:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        count = 0
        for tag in soup.find_all("a", href=True):
            href = tag["href"]
            if href.startswith("#"):
                continue
            normalized = normalize_url(href, base_url)
            try:
                _, status = fetch_page(normalized)
                if status == 404:
                    count += 1
            except Exception:
                continue
        return count

    def run_lighthouse(self, url: str) -> dict:
        try:
            result = subprocess.run(
                ["lighthouse", url, "--quiet", "--output=json", "--chrome-flags=--headless"],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(result.stdout)
            audits = data.get("audits", {})
            return {
                "fcp": float(audits.get("first-contentful-paint", {}).get("numericValue", 0)) / 1000,
                "lcp": float(audits.get("largest-contentful-paint", {}).get("numericValue", 0)) / 1000,
            }
        except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError):
            return {"fcp": 0.0, "lcp": 0.0}

    def compute_score(self, fcp: float, lcp: float, mobile: bool, redirect_length: int, num_404s: int, schema_valid: bool) -> float:
        score = 0
        score += max(0, 30 - fcp * 10)
        score += max(0, 30 - lcp * 8)
        score += 20 if mobile else 0
        score += max(0, 10 - redirect_length * 2)
        score += max(0, 10 - num_404s * 2)
        score += 10 if schema_valid else 0
        return min(max(score, 0), 100)

    def audit_url(self, url: str) -> TechnicalAudit:
        text, status = fetch_page(url)
        redirect_count = self.check_redirects(url)
        sitemap_valid = self.check_sitemap(url)
        robots_valid = self.check_robots(url)
        num_404s = self.detect_404_links(text or "", url) if text else 0
        lighthouse = self.run_lighthouse(url)
        fcp = lighthouse["fcp"]
        lcp = lighthouse["lcp"]
        mobile_friendly = robots_valid and status == 200
        schema_valid = self.validate_structured_data(text or "")
        score = self.compute_score(fcp, lcp, mobile_friendly, redirect_count, num_404s, schema_valid)
        fix_list = []
        if redirect_count > 3:
            fix_list.append(f"Reduce redirect chain length for {url}")
        if num_404s > 0:
            fix_list.append(f"Fix {num_404s} broken internal links on {url}")
        if not sitemap_valid:
            fix_list.append("Create or fix sitemap.xml")
        if not robots_valid:
            fix_list.append("Fix robots.txt")
        if not schema_valid:
            fix_list.append("Add or fix Schema.org JSON-LD structured data")

        audit = TechnicalAudit(
            url=url,
            timestamp=datetime.utcnow(),
            score_fcp=fcp,
            score_lcp=lcp,
            mobile_friendly=mobile_friendly,
            redirect_chain_length=redirect_count,
            num_404s=num_404s,
            structured_data_valid=schema_valid,
            technical_score=score,
            fix_list=fix_list,
        )

        try:
            self.session.add(audit)
            self.session.commit()
        except SQLAlchemyError:
            self.session.rollback()
            raise
        return audit

    def audit_all_pages(self, limit: int = 50) -> list[TechnicalAudit]:
        records = self.session.query(UrlRecord).order_by(UrlRecord.last_crawled.desc()).limit(limit).all()
        audits = []
        for record in records:
            try:
                audits.append(self.audit_url(record.url))
            except Exception:
                logger.exception("Failed to audit %s", record.url)
        return audits
