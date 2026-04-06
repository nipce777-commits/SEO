import json
import logging
import os
import requests
from datetime import datetime
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sqlalchemy.exc import SQLAlchemyError
from .config import settings
from .db import get_session
from .models import ContentDraft, InternalLinkGraph
from .utils import openai_chat_completion, readability_score

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class ContentEngine:
    def __init__(self):
        self.session = get_session()
        self.qdrant = None
        if settings.qdrant_url:
            self.qdrant = QdrantClient(url=str(settings.qdrant_url))

    def internal_link_suggestions(self, keyword: str, limit: int = 5) -> list[str]:
        links = (
            self.session.query(InternalLinkGraph.to_url)
            .filter(InternalLinkGraph.from_url.contains(keyword))
            .limit(limit)
            .all()
        )
        return [item[0] for item in links if item[0]]

    def generate_outline(self, keyword: str) -> str:
        prompt = [
            {"role": "system", "content": "You generate structured SEO outlines for long-form content."},
            {
                "role": "user",
                "content": f"Create an H2/H3 outline with LSI keywords for the topic: {keyword}. Include 6-8 headings and a short introduction."
            },
        ]
        return openai_chat_completion(prompt, temperature=0.6)

    def generate_article(self, keyword: str, outline: str, internal_links: list[str]) -> dict:
        link_text = "\n".join([f"Link to relevant content: {url}" for url in internal_links])
        prompt = [
            {"role": "system", "content": "You write detailed SEO-friendly articles with HTML sections."},
            {
                "role": "user",
                "content": (
                    f"Write a 1800-2200 word article for '{keyword}' using this outline:\n{outline}\n"
                    "Use at least 3 internal links when appropriate. Maintain 1-2% keyword density and avoid duplicate text. "
                    f"{link_text}"
                )
            },
        ]
        body = openai_chat_completion(prompt, temperature=0.7)
        html = f"<article><h1>{keyword}</h1>{body}</article>"
        score = readability_score(body)
        schema = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": keyword,
            "datePublished": datetime.utcnow().isoformat(),
        }
        return {
            "title": f"{keyword} - Complete Guide",
            "body_html": html,
            "summary": body[:300].strip(),
            "readability": score,
            "schema": schema,
        }

    def publish_to_wordpress(self, title: str, body_html: str) -> dict:
        if not settings.wordpress_url or not settings.wordpress_user or not settings.wordpress_password:
            raise RuntimeError("WordPress credentials are not configured")
        endpoint = f"{settings.wordpress_url.rstrip('/')}/wp-json/wp/v2/posts"
        payload = {"title": title, "content": body_html, "status": "draft"}
        auth = (settings.wordpress_user, settings.wordpress_password.get_secret_value())
        response = requests.post(endpoint, json=payload, auth=auth, timeout=20)
        response.raise_for_status()
        return response.json()

    def store_content_draft(self, keyword: str, title: str, body_html: str, metadata: dict, url: str | None = None):
        draft = ContentDraft(
            keyword=keyword,
            url=url or "",
            title=title,
            body_html=body_html,
            summary=body_html[:300],
            metadata=metadata,
            created_at=datetime.utcnow(),
        )
        self.session.add(draft)
        try:
            self.session.commit()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def embed_content(self, content: str, metadata: dict):
        if not self.qdrant:
            return
        try:
            embedding = self._embed_text(content)
            if not self.qdrant.get_collection(collection_name="content_embeddings"):
                self.qdrant.recreate_collection(
                    collection_name="content_embeddings",
                    vectors_config=qmodels.VectorParams(size=len(embedding), distance=qmodels.Distance.COSINE),
                )
            self.qdrant.upsert(
                collection_name="content_embeddings",
                points=[
                    qmodels.PointStruct(id=hash(metadata["keyword"]), vector=embedding, payload=metadata),
                ],
            )
        except Exception:
            logger.exception("Qdrant embedding failed")

    def _embed_text(self, content: str) -> list[float]:
        if not settings.openai_api_key:
            return []
        import openai

        openai.api_key = settings.openai_api_key.get_secret_value()
        result = openai.Embedding.create(model="text-embedding-3-large", input=content)
        return result.data[0].embedding

    def save_markdown(self, title: str, body_html: str, file_name: str):
        markdown = f"# {title}\n\n{body_html}\n"
        output_dir = os.path.join(os.getcwd(), "generated_content")
        os.makedirs(output_dir, exist_ok=True)
        path = os.path.join(output_dir, file_name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(markdown)
        return path
