import re
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import requests

from ingestion.http_client import build_session
from ingestion.models import Project

log = logging.getLogger(__name__)

ALGOLIA_URL = "https://hn.algolia.com/api/v1/search"
QUERIES = ["LLM", "AI agent", "RAG", "open source model", "MCP"]

TOOL_HOSTS = {"github.com", "www.github.com", "huggingface.co"}
AI_TERMS = re.compile(
    r"\b(llms?|ai|agents?|agentic|rag|mcp|gpt|embeddings?|inference|ml|neural|"
    r"transformers?|diffusion|vector|ollama|langchain|copilot|claude|qwen|llama|mistral|gemini)\b",
    re.IGNORECASE,
)

def _clean_url(url: str) -> str:
    """https://github.com/owner/repo/tree/main/docs -> https://github.com/owner/repo"""
    parsed = urlparse(url)
    if parsed.netloc.lower() in ("github.com", "www.github.com"):
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2:
            return f"https://github.com/{parts[0]}/{parts[1].removesuffix('.git')}"
    return url


def _is_tool_story(url: str, title: str) -> bool:
    host = urlparse(url).netloc.lower() if url else ""
    is_tool = host in TOOL_HOSTS or title.lower().startswith("show hn")
    return is_tool and bool(AI_TERMS.search(title))


def fetch_hackernews_projects(days: int = 7, min_points: int = 30, per_query: int = 30) -> list[Project]:
    since_ts = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    session = build_session()
    found: dict[str, Project] = {}

    for query in QUERIES:
        params = {
            "query": query,
            "tags": "story",
            "numericFilters": f"created_at_i>{since_ts},points>={min_points}",
            "hitsPerPage": per_query,
        }
        try:
            resp = session.get(ALGOLIA_URL, params=params, timeout=20)
            resp.raise_for_status()
        except requests.RequestException as exc:
            log.warning("HN search failed for '%s': %s", query, exc)
            continue

        hits = resp.json().get("hits", [])
        kept = 0
        for hit in hits:
            title, url = hit.get("title") or "", hit.get("url") or ""
            if not _is_tool_story(url, title):
                continue                                    # skip news articles
            object_id = hit["objectID"]
            discussion = f"https://news.ycombinator.com/item?id={object_id}"
            link = _clean_url(url) if url else discussion
            name = link.rstrip("/").split("/")[-1] if "github.com" in link else title.removeprefix("Show HN:").strip()
            found.setdefault(object_id, Project(
                source="hackernews",
                external_id=object_id,
                name=name,
                url=link,
                description=title,
                stars=hit.get("points", 0),
                created_at=hit.get("created_at"),
                discussion_url=discussion,
            ))
            kept += 1
        log.info("query=%-18s -> %2d stories, %2d kept as tools", query, len(hits), kept)

    projects = sorted(found.values(), key=lambda p: p.stars, reverse=True)
    log.info("Hacker News: %d tool stories", len(projects))
    return projects


if __name__ == "__main__":
    from config import setup_logging
    setup_logging()
    for p in fetch_hackernews_projects()[:10]:
        print(f"{p.stars:>5} pts | {p.url[:55]:<55} | {p.description[:50]}")