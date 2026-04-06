import logging
from datetime import datetime
import numpy as np
import requests
from sqlalchemy.exc import SQLAlchemyError
from .db import get_session
from .models import Keyword, RankHistory
from .config import settings

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class RankTracker:
    def __init__(self):
        self.session = get_session()

    def fetch_serp(self, keyword: str) -> list[dict]:
        if settings.serpapi_api_key:
            url = "https://serpapi.com/search.json"
            params = {
                "engine": "google",
                "q": keyword,
                "api_key": settings.serpapi_api_key.get_secret_value(),
                "num": 20,
                "google_domain": "google.com",
            }
            try:
                response = requests.get(url, params=params, timeout=20)
                data = response.json()
                return data.get("organic_results", [])
            except Exception:
                logger.warning("Failed to fetch SERP for %s", keyword)
                return []
        return []

    def update_rank_history(self, keyword_record: Keyword):
        results = self.fetch_serp(keyword_record.keyword)
        found_rank = None
        for index, result in enumerate(results, start=1):
            title = result.get("title", "")
            snippet = result.get("snippet", "")
            if keyword_record.keyword.lower() in (title + " " + snippet).lower():
                found_rank = index
                rank = RankHistory(
                    keyword_id=keyword_record.id,
                    check_date=datetime.utcnow(),
                    position=index,
                    url_ranking=result.get("link", ""),
                )
                self.session.add(rank)
                keyword_record.last_rank = index
                keyword_record.last_checked = datetime.utcnow()
                break
        if found_rank is None:
            logger.info("Keyword not found in top 20 results: %s", keyword_record.keyword)
        try:
            self.session.commit()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def alert_rank_drop(self, threshold: int = 3):
        keywords = self.session.query(Keyword).filter(Keyword.search_volume > 100).all()
        for keyword in keywords:
            if keyword.last_rank and keyword.last_rank > threshold:
                logger.warning("Rank drop detected for %s: %s", keyword.keyword, keyword.last_rank)

    def compute_rank_action_correlation(self, keyword_id: int) -> float | None:
        history = (
            self.session.query(RankHistory)
            .filter(RankHistory.keyword_id == keyword_id)
            .order_by(RankHistory.check_date.asc())
            .all()
        )
        if len(history) < 2:
            return None
        dates = np.array([record.check_date.timestamp() for record in history])
        positions = np.array([record.position for record in history])
        if np.std(dates) == 0 or np.std(positions) == 0:
            return None
        return float(np.corrcoef(dates, positions)[0, 1])

    def check_all_correlations(self):
        keywords = self.session.query(Keyword).all()
        correlations = {}
        for keyword in keywords:
            value = self.compute_rank_action_correlation(keyword.id)
            if value is not None:
                correlations[keyword.keyword] = value
        return correlations
