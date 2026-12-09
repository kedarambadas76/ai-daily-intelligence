import logging
from datetime import date, timedelta

import requests

from config import settings
from ingestion.http_client import build_session
from ingestion.models import Project

log = logging.getLogger(__name__)

SEARCH_URL = "https://api.github.com/search/repositories"
TOPICS = ["llm", "rag", "ai-agents", "generative-ai", "machine-learning"]


def _session() -> requests.Session:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return build_session(headers)


def _to_project(item: dict) -> Project:
    return Project(
        source="github",
        external_id=item["full_name"],
        name=item["name"],
        url=item["html_url"],
        description=item.get("description") or "",
        stars=item.get("stargazers_count", 0),
        language=item.get("language"),
        topics=item.get("topics", []),
        created_at=item.get("created_at"),
    )


def fetch_github_projects(days: int = 14, min_stars: int = 20, per_topic: int = 10) -> list[Project]:
    since = (date.today() - timedelta(days=days)).isoformat()
    session = _session()
    found: dict[str, Project] = {}

    for topic in TOPICS:
        query = f"topic:{topic} created:>={since} stars:>={min_stars} archived:false"
        params = {"q": query, "sort": "stars", "order": "desc", "per_page": per_topic}
        try:
            resp = session.get(SEARCH_URL, params=params, timeout=20)
            resp.raise_for_status()
        except requests.RequestException as exc:
            log.warning("GitHub search failed for topic '%s': %s", topic, exc)
            continue                                  # one failed topic must not stop the others

        items = resp.json().get("items", [])
        log.info("topic=%-16s -> %2d repos (rate limit left: %s)",
                 topic, len(items), resp.headers.get("X-RateLimit-Remaining"))
        for item in items:
            project = _to_project(item)
            found.setdefault(project.external_id, project)   # keep the first copy, skip duplicates

    projects = sorted(found.values(), key=lambda p: p.stars, reverse=True)
    log.info("GitHub: %d unique projects since %s", len(projects), since)
    return projects


if __name__ == "__main__":
    from config import setup_logging
    setup_logging()
    for p in fetch_github_projects()[:10]:
        print(f"{p.stars:>6} stars | {p.external_id:<45} | {p.language or '-':<10} | {p.description[:60]}")