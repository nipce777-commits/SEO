import hashlib
import random
import re
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from .config import settings
import openai

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
]


def random_user_agent() -> str:
    return random.choice(USER_AGENTS)


def normalize_url(url: str, base: str | None = None) -> str:
    if base:
        url = urljoin(base, url)
    parsed = urlparse(url)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    return f"{scheme}://{netloc}{path}".rstrip("/")


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract_links(html: str, base_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        if href.startswith("#") or href.lower().startswith("javascript:"):
            continue
        try:
            normalized = normalize_url(href, base_url)
            links.add(normalized)
        except Exception:
            continue
    return list(links)


def fetch_page(url: str, timeout: int = 20) -> tuple[str | None, int]:
    headers = {"User-Agent": random_user_agent()}
    try:
        response = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        return response.text, response.status_code
    except requests.RequestException:
        return None, 0


def get_robots_rules(base_url: str) -> str | None:
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    text, _ = fetch_page(robots_url)
    return text


def count_sentences(text: str) -> int:
    return max(1, len(re.findall(r"[.!?]+", text)))


def count_syllables(word: str) -> int:
    word = word.lower()
    vowels = "aeiouy"
    count = 0
    previous_was_vowel = False
    for char in word:
        if char in vowels and not previous_was_vowel:
            count += 1
            previous_was_vowel = True
        else:
            previous_was_vowel = char in vowels
    if word.endswith("e"):
        count = max(1, count - 1)
    return max(count, 1)


def syllable_count(text: str) -> int:
    words = re.findall(r"[a-zA-Z]+", text)
    return sum(count_syllables(word) for word in words)


def readability_score(text: str) -> float:
    words = re.findall(r"\w+", text)
    total_words = max(1, len(words))
    sentences = count_sentences(text)
    syllables = max(1, syllable_count(text))
    score = 206.835 - 1.015 * (total_words / sentences) - 84.6 * (syllables / total_words)
    return score


def openai_chat_completion(messages: list[dict], temperature: float = 0.7) -> str:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    openai.api_key = settings.openai_api_key.get_secret_value()
    response = openai.ChatCompletion.create(
        model="gpt-4o-mini",
        messages=messages,
        temperature=temperature,
        max_tokens=1200,
    )
    return response.choices[0].message.content.strip()
