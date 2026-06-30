"""Google Search Console connector.

Feeds real telemetry into the brain (queries, impressions, clicks, position,
indexing status) and powers the manual-action / indexing safety monitor.

Auth uses a service-account or OAuth credentials JSON whose path is given by
``settings.gsc_credentials_json``. All Google imports are lazy so the package
imports without the Google client libraries installed.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from ..config import settings

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/webmasters"]


class SearchConsole:
    def __init__(self):
        self._service = None

    @property
    def enabled(self) -> bool:
        return bool(settings.gsc_credentials_json and settings.gsc_site_url)

    def _build(self):
        if self._service is not None:
            return self._service
        if not self.enabled:
            raise RuntimeError("GSC is not configured (gsc_credentials_json / gsc_site_url)")
        from google.oauth2 import service_account  # lazy
        from googleapiclient.discovery import build  # lazy

        creds = service_account.Credentials.from_service_account_file(
            settings.gsc_credentials_json, scopes=SCOPES
        )
        self._service = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
        return self._service

    def search_analytics(
        self,
        *,
        days: int = 28,
        dimensions: list[str] | None = None,
        row_limit: int = 1000,
    ) -> list[dict]:
        """Return Search Analytics rows (clicks, impressions, ctr, position)."""
        if not self.enabled:
            logger.info("GSC disabled; returning empty search analytics")
            return []
        service = self._build()
        end = date.today()
        start = end - timedelta(days=days)
        body = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "dimensions": dimensions or ["query", "page"],
            "rowLimit": row_limit,
        }
        resp = (
            service.searchanalytics()
            .query(siteUrl=settings.gsc_site_url, body=body)
            .execute()
        )
        return resp.get("rows", [])

    def ctr_opportunities(self, *, min_impressions: int = 100, max_ctr: float = 0.02) -> list[dict]:
        """Pages with many impressions but low CTR — title/meta improvement targets."""
        rows = self.search_analytics(dimensions=["page"])
        out = []
        for r in rows:
            impressions = r.get("impressions", 0)
            ctr = r.get("ctr", 0.0)
            if impressions >= min_impressions and ctr <= max_ctr:
                out.append(
                    {
                        "page": r.get("keys", [""])[0],
                        "impressions": impressions,
                        "ctr": ctr,
                        "position": r.get("position"),
                    }
                )
        return out

    def submit_sitemap(self, sitemap_url: str) -> bool:
        if not self.enabled:
            return False
        service = self._build()
        service.sitemaps().submit(
            siteUrl=settings.gsc_site_url, feedpath=sitemap_url
        ).execute()
        return True

    def inspect_url(self, url: str) -> dict:
        """URL Inspection: index status / coverage / verdict for ``url``."""
        if not self.enabled:
            return {}
        service = self._build()
        body = {"inspectionUrl": url, "siteUrl": settings.gsc_site_url}
        resp = service.urlInspection().index().inspect(body=body).execute()
        return resp.get("inspectionResult", {})

    def has_manual_action(self, sample_url: str | None = None) -> bool:
        """Best-effort manual-action / indexing-failure signal for the safety brake.

        The GSC API does not expose the Manual Actions report directly, so we
        approximate: if a representative URL reports a non-indexable verdict for
        reasons unrelated to crawl timing, treat it as a danger signal.
        """
        url = sample_url or settings.gsc_site_url.rstrip("/") + "/"
        try:
            result = self.inspect_url(url)
        except Exception:
            logger.exception("URL inspection failed for %s", url)
            return False
        status = result.get("indexStatusResult", {})
        verdict = status.get("verdict", "")
        coverage = status.get("coverageState", "")
        if verdict == "FAIL" and "crawl" not in coverage.lower():
            logger.warning("GSC danger signal for %s: %s / %s", url, verdict, coverage)
            return True
        return False
