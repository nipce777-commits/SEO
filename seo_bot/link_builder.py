import logging
import smtplib
from email.message import EmailMessage
from datetime import datetime
import re
import requests
from sqlalchemy.exc import SQLAlchemyError
from .config import settings
from .db import get_session
from .models import OutreachTarget
from .utils import openai_chat_completion

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class LinkBuilder:
    def __init__(self):
        self.session = get_session()

    def search_targets(self, niche: str, queries: list[str]) -> list[str]:
        targets = []
        if settings.serpapi_api_key:
            for query in queries:
                url = "https://serpapi.com/search.json"
                params = {
                    "engine": "google",
                    "q": f"{niche} {query}",
                    "api_key": settings.serpapi_api_key.get_secret_value(),
                    "num": 10,
                }
                try:
                    response = requests.get(url, params=params, timeout=20)
                    data = response.json()
                    for item in data.get("organic_results", []):
                        link = item.get("link")
                        if link:
                            targets.append(link)
                except Exception:
                    logger.warning("Failed to fetch outreach targets for query %s", query)
                    continue
        return list(dict.fromkeys(targets))

    def filter_targets(self, urls: list[str]) -> list[dict]:
        filtered = []
        for url in urls:
            filtered.append({"target_url": url, "domain_authority": 20, "contact_email": self.extract_contact_email(url)})
        return filtered

    def extract_contact_email(self, url: str) -> str:
        try:
            response = requests.get(url, timeout=15)
            if response.status_code != 200:
                return ""
            matches = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", response.text)
            return matches[0] if matches else ""
        except Exception:
            return ""

    def generate_email(self, target_url: str, niche: str) -> dict:
        prompt = [
            {"role": "system", "content": "You draft personalized outreach emails for guest posts and link requests."},
            {
                "role": "user",
                "content": (
                    f"Create a polite outreach email to {target_url} from a site in the {niche} niche. "
                    "Mention why the target site is relevant, reference content and ask about guest post or resource link opportunities."
                )
            },
        ]
        body = openai_chat_completion(prompt, temperature=0.7)
        return {"subject": f"Link opportunity for {niche}", "body": body}

    def send_email(self, to_address: str, subject: str, body: str):
        if not settings.smtp_host or not settings.smtp_user or not settings.smtp_password:
            raise RuntimeError("SMTP configuration is not set")
        msg = EmailMessage()
        msg["From"] = settings.smtp_user
        msg["To"] = to_address
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(msg)

    def record_outreach(self, target_url: str, domain_authority: int, contact_email: str, subject: str):
        existing = self.session.query(OutreachTarget).filter(OutreachTarget.target_url == target_url).one_or_none()
        if existing:
            existing.status = "sent"
            existing.sent_at = datetime.utcnow()
            existing.email_template_used = subject
            existing.contact_email = contact_email or existing.contact_email
        else:
            self.session.add(
                OutreachTarget(
                    target_url=target_url,
                    domain_authority=domain_authority,
                    contact_email=contact_email,
                    email_template_used=subject,
                    status="sent",
                    sent_at=datetime.utcnow(),
                )
            )
        try:
            self.session.commit()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def schedule_follow_up(self, outreach_id: int):
        existing = self.session.query(OutreachTarget).filter(OutreachTarget.id == outreach_id).one_or_none()
        if not existing:
            return
        existing.follow_up_count += 1
        existing.status = "follow_up_sent"
        existing.last_response = "Reminder scheduled"
        try:
            self.session.commit()
        except SQLAlchemyError:
            self.session.rollback()
            raise
