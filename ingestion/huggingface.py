import logging
from datetime import datetime, timedelta, timezone

import requests

from ingestion.http_client import build_session
from ingestion.models import Project

log = logging.getLogger(__name__)

API = "https://huggingface.co/api"
KINDS = {                                   # API path -> (id prefix, web URL prefix)
    "models": ("model", "https://huggingface.co/"),
    "spaces": ("space", "https://huggingface.co/spaces/"),
}


def _is_recent(created_at: str | None, max_age_days: int) -> bool:
    if not created_at:
        return False
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    return created >= datetime.now(timezone.utc) - timedelta(days=max_age_days)

def _is_derivative(item: dict) -> bool:
    """Quantized / fine-tuned / merged copies carry a 'base_model:...' tag."""
    return any(t.startswith("base_model:") for t in item.get("tags", []))

def _to_project(item: dict, kind: str) -> Project:
    prefix, web = KINDS[kind]
    repo_id = item["id"]                                    # e.g. "Qwen/Qwen2.5-3B-Instruct"
    task = item.get("pipeline_tag") or item.get("sdk")      # model task, or a Space's framework (gradio...)
    topics = [t for t in [task, item.get("library_name")] if t]
    return Project(
        source="huggingface",
        external_id=f"{prefix}:{repo_id}",                  # a model and a Space can share a name
        name=repo_id.split("/")[-1],
        url=f"{web}{repo_id}",
        description=f"Hugging Face {prefix}" + (f" ({task})" if task else ""),
        stars=item.get("likes", 0),
        topics=topics,
        created_at=item.get("createdAt"),
    )


def fetch_huggingface_projects(limit: int = 30, max_age_days: int = 30) -> list[Project]:
    session = build_session()
    projects: list[Project] = []

    for kind in KINDS:
        params = {"sort": "trendingScore", "direction": -1, "limit": limit}
        try:
            resp = session.get(f"{API}/{kind}", params=params, timeout=20)
            resp.raise_for_status()
        except requests.RequestException as exc:
            log.warning("Hugging Face %s request failed: %s", kind, exc)
            continue

        items = resp.json()
        recent = [i for i in items if _is_recent(i.get("createdAt"), max_age_days)]
        originals = [i for i in recent if not _is_derivative(i)]
        log.info("%-6s -> %2d trending, %2d recent, %2d originals (skipped %d copies)",
                 kind, len(items), len(recent), len(originals), len(recent) - len(originals))
        projects.extend(_to_project(i, kind) for i in originals)

    projects.sort(key=lambda p: p.stars, reverse=True)
    log.info("Hugging Face: %d projects", len(projects))
    return projects


if __name__ == "__main__":
    from config import setup_logging
    setup_logging()
    for p in fetch_huggingface_projects()[:10]:
        print(f"{p.stars:>6} likes | {p.external_id:<55} | {p.description}")