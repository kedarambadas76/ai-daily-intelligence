import logging
from processing.readme_parser import process_readmes
from config import setup_logging
from database.db import init_db, upsert_projects
from ingestion.github import fetch_github_projects
from ingestion.hackernews import fetch_hackernews_projects
from ingestion.huggingface import fetch_huggingface_projects
from processing.quality_filter import apply_quality_filter

log = logging.getLogger("pipeline")

COLLECTORS = [
    ("github", fetch_github_projects),
    ("huggingface", fetch_huggingface_projects),
    ("hackernews", fetch_hackernews_projects),
]


def run_collection() -> None:
    init_db()
    projects = []
    for name, fetch in COLLECTORS:
        try:
            projects.extend(fetch())
        except Exception:
            log.exception("Collector '%s' crashed, continuing with the others", name)
    apply_quality_filter(projects)
    counts = upsert_projects(projects)
    log.info("Collection done: %d collected | %d new | %d seen before",
             len(projects), counts["new"], counts["seen_again"])


if __name__ == "__main__":
    setup_logging()
    run_collection()
    process_readmes()