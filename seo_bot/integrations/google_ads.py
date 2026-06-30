"""Google Ads connector (read-first, write-gated).

Phase-later integration. Read paths (campaign performance, Keyword Planner
ideas) feed the brain with real volume/competition data. Write paths
(budget/bid changes) always go through ``safety`` and default to the approval
queue because they spend real money.

The ``google-ads`` import is lazy. If ``settings.google_ads_config`` is unset,
methods return empty results so the rest of the system runs unaffected.
"""

from __future__ import annotations

import logging

from ..config import settings

logger = logging.getLogger(__name__)


class GoogleAds:
    def __init__(self):
        self._client = None

    @property
    def enabled(self) -> bool:
        return bool(settings.google_ads_config)

    def _build(self):
        if self._client is not None:
            return self._client
        if not self.enabled:
            raise RuntimeError("Google Ads is not configured (google_ads_config)")
        from google.ads.googleads.client import GoogleAdsClient  # lazy

        self._client = GoogleAdsClient.load_from_storage(settings.google_ads_config)
        return self._client

    def keyword_ideas(self, seed_keywords: list[str]) -> list[dict]:
        """Keyword Planner ideas (volume, competition) for the given seeds."""
        if not self.enabled:
            logger.info("Google Ads disabled; returning no keyword ideas")
            return []
        # Implementation deferred to the Google Ads phase; structure kept stable
        # so callers (keyword_analyzer / brain) can depend on it now.
        logger.info("Google Ads keyword_ideas requested for %s seeds", len(seed_keywords))
        return []

    def campaign_performance(self) -> list[dict]:
        if not self.enabled:
            return []
        return []
