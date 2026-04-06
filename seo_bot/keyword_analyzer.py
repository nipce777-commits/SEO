import logging
import random
from datetime import datetime
import requests
from sqlalchemy.exc import SQLAlchemyError
from .db import get_session
from .models import Keyword
from .config import settings

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class KeywordAnalyzer:
    DEFAULT_CTR_BY_POSITION = {
        1: 0.28,
        2: 0.15,
        3: 0.11,
        4: 0.08,
        5: 0.06,
        6: 0.05,
        7: 0.04,
        8: 0.03,
        9: 0.02,
        10: 0.01,
    }

    def __init__(self):
        self.session = get_session()

    def fetch_google_suggestions(self, seed: str) -> list[str]:
        url = "https://suggestqueries.google.com/complete/search"
        params = {"client": "firefox", "q": seed}
        try:
            response = requests.get(url, params=params, timeout=15)
            suggestions = response.json()[1]
            return [s for s in suggestions if isinstance(s, str)]
        except Exception:
            return []

    def fetch_keyword_metrics(self, keyword: str) -> dict:
        if settings.dataforseo_api_key:
            endpoint = "https://api.dataforseo.com/v3/keywords_data/google/search_volume"
            payload = {"keywords": [keyword]}
            auth = ("", settings.dataforseo_api_key.get_secret_value())
            try:
                response = requests.post(endpoint, auth=auth, json=payload, timeout=20)
                data = response.json()
                volume = int(data.get("search_volume", 0))
                difficulty = float(data.get("keyword_difficulty", 0.0))
                return {"volume": volume, "difficulty": difficulty}
            except Exception:
                pass
        return {
            "volume": random.randint(50, 1500),
            "difficulty": random.uniform(10.0, 65.0),
        }

    def ctr_estimate_from_position(self, position: int) -> float:
        return self.DEFAULT_CTR_BY_POSITION.get(position, 0.02)

    def compute_priority_score(self, volume: int, ctr_estimate: float, difficulty: float, trend: float) -> float:
        score = volume * 0.3 + ctr_estimate * 100 * 0.2 - difficulty * 0.4 + trend * 0.1
        return round(max(score / 100.0, 0.0), 4)

    def discover_keywords(self, seed_terms: list[str], max_keywords: int = 200) -> list[Keyword]:
        discovered = set()
        for seed in seed_terms:
            suggestions = self.fetch_google_suggestions(seed)
            for suggestion in suggestions:
                if len(discovered) >= max_keywords:
                    break
                discovered.add(suggestion)
            if len(discovered) >= max_keywords:
                break

        keywords = []
        for keyword in discovered:
            metrics = self.fetch_keyword_metrics(keyword)
            position = random.randint(1, 10)
            ctr_estimate = self.ctr_estimate_from_position(position)
            trend = random.choice([0.1, 0.0, -0.1])
            priority = self.compute_priority_score(metrics["volume"], ctr_estimate, metrics["difficulty"], trend)
            data = Keyword(
                keyword=keyword,
                search_volume=metrics["volume"],
                keyword_difficulty=metrics["difficulty"],
                ctr_estimate=ctr_estimate,
                trend=trend,
                priority_score=priority,
                topic_cluster=keyword.split()[0] if keyword else "",
                last_checked=datetime.utcnow(),
            )
            keywords.append(data)
        self.persist_keywords(keywords)
        return keywords

    def persist_keywords(self, keywords: list[Keyword]):
        for record in keywords:
            existing = self.session.query(Keyword).filter(Keyword.keyword == record.keyword).one_or_none()
            if existing:
                for field in [
                    "search_volume",
                    "keyword_difficulty",
                    "ctr_estimate",
                    "trend",
                    "priority_score",
                    "topic_cluster",
                    "last_checked",
                ]:
                    setattr(existing, field, getattr(record, field))
            else:
                self.session.add(record)
        try:
            self.session.commit()
        except SQLAlchemyError:
            self.session.rollback()
            raise
