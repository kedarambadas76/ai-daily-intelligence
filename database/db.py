import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from config import settings
from ingestion.models import Project
from processing.deduplication import canonical_url

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_url   TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    description     TEXT,
    language        TEXT,
    topics          TEXT,                   -- JSON list
    sources         TEXT NOT NULL,          -- JSON list, e.g. ["github", "hackernews"]
    external_ids    TEXT NOT NULL,          -- JSON {source: id}
    popularity      TEXT NOT NULL,          -- JSON {source: stars/likes/points}
    discussion_url  TEXT,
    created_at      TEXT,
    first_seen_at   TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'new',   -- new | filtered | readme_ready | analyzed | reported
    filter_reason   TEXT,
    readme          TEXT,
    readme_status   TEXT
);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def get_conn():
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.sqlite_path)
    conn.row_factory = sqlite3.Row          # rows behave like dicts: row["name"]
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def upsert_projects(projects: list[Project]) -> dict:
    counts = {"new": 0, "seen_again": 0}
    with get_conn() as conn:
        for p in projects:
            url = canonical_url(p.url)
            row = conn.execute(
                "SELECT id, sources, external_ids, popularity FROM projects WHERE canonical_url = ?", (url,)
            ).fetchone()

            if row is None:
                conn.execute(
                    """INSERT INTO projects (canonical_url, name, description, language, topics, sources,
                           external_ids, popularity, discussion_url, created_at, first_seen_at, last_seen_at,
                           status, filter_reason)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (url, p.name, p.description, p.language, json.dumps(p.topics), json.dumps([p.source]),
                     json.dumps({p.source: p.external_id}), json.dumps({p.source: p.stars}),
                     p.discussion_url, p.created_at, _now(), _now(),
                     "filtered" if p.filter_reason else "new", p.filter_reason),
                )
                counts["new"] += 1
            else:
                sources = sorted(set(json.loads(row["sources"])) | {p.source})
                ids = json.loads(row["external_ids"]) | {p.source: p.external_id}
                pop = json.loads(row["popularity"]) | {p.source: p.stars}
                conn.execute(
                    """UPDATE projects SET sources = ?, external_ids = ?, popularity = ?, last_seen_at = ?,
                           discussion_url = COALESCE(discussion_url, ?)
                       WHERE id = ?""",
                    (json.dumps(sources), json.dumps(ids), json.dumps(pop), _now(), p.discussion_url, row["id"]),
                )
                counts["seen_again"] += 1
    return counts


def get_projects_by_status(status: str, limit: int | None = None) -> list[sqlite3.Row]:
    sql = "SELECT * FROM projects WHERE status = ? ORDER BY first_seen_at DESC"
    params: tuple = (status,)
    if limit:
        sql += " LIMIT ?"
        params += (limit,)
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()
    
def update_readme(project_id: int, readme: str | None, readme_status: str,
                  status: str, filter_reason: str | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            """UPDATE projects
               SET readme = ?, readme_status = ?, status = ?,
                   filter_reason = COALESCE(?, filter_reason)
               WHERE id = ?""",
            (readme, readme_status, status, filter_reason, project_id),
        )