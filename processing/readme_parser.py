import logging
import re
from collections import Counter
from urllib.parse import urlparse

import requests

from database.db import get_projects_by_status, update_readme
from ingestion.github import github_session
from ingestion.http_client import build_session

log = logging.getLogger(__name__)

MAX_CHARS = 30_000
MIN_README_CHARS = 300
BAIT_MAX_README_CHARS = 3_000

FRONT_MATTER = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
EMPTY_LINK = re.compile(r"\[\s*\]\([^)]*\)")          # what's left of [![badge](img)](link)
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
HTML_TAG = re.compile(r"<[^>]+>")
FENCE = re.compile(r"^\s*```.*$", re.MULTILINE)
BLANK_LINES = re.compile(r"\n{3,}")
DOWNLOAD_BAIT = re.compile(r"\.(zip|exe|rar|7z|msi|dmg)\b", re.IGNORECASE)


def fetch_raw_readme(url: str, gh: requests.Session, hf: requests.Session) -> tuple[str, str | None]:
    """Returns (status, markdown). status: ok | missing | gated | unsupported. Network errors raise."""
    parsed = urlparse(url)
    host = parsed.netloc
    parts = [p for p in parsed.path.split("/") if p]

    if host == "github.com" and len(parts) >= 2:
        resp = gh.get(f"https://api.github.com/repos/{parts[0]}/{parts[1]}/readme",
                      headers={"Accept": "application/vnd.github.raw+json"}, timeout=20)
    elif host == "huggingface.co" and parts:
        resp = hf.get(f"https://huggingface.co/{'/'.join(parts)}/raw/main/README.md", timeout=20)
    else:
        return "unsupported", None

    if resp.status_code == 404:
        return "missing", None
    if host == "huggingface.co" and resp.status_code in (401, 403):
        return "gated", None      # license must be accepted on the website: permanent, not a glitch
    resp.raise_for_status()
    return "ok", resp.text


def clean_markdown(md: str) -> str:
    text = FRONT_MATTER.sub("", md)
    text = HTML_COMMENT.sub("", text)
    text = IMAGE.sub("", text)
    text = EMPTY_LINK.sub("", text)
    text = LINK.sub(r"\1", text)
    text = HTML_TAG.sub("", text)
    text = FENCE.sub("", text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    return BLANK_LINES.sub("\n\n", text).strip()[:MAX_CHARS]


def readme_flags(raw: str, clean: str, language: str | None) -> list[str]:
    flags = []
    if len(clean) < MIN_README_CHARS:
        flags.append(f"README very short ({len(clean)} chars)")
    if DOWNLOAD_BAIT.search(raw) and len(clean) < BAIT_MAX_README_CHARS:
        flags.append("short README pointing to a downloadable archive/executable")
    if not language:
        flags.append("no detected programming language")
    return flags


def process_readmes(limit: int | None = None) -> Counter:
    rows = get_projects_by_status("new", limit)
    gh, hf = github_session(), build_session()
    counts: Counter = Counter()

    for row in rows:
        url = row["canonical_url"]
        try:
            status, raw = fetch_raw_readme(url, gh, hf)
        except requests.RequestException as exc:
            log.warning("README fetch failed for %s: %s (stays 'new', retried next run)", url, exc)
            counts["error"] += 1
            continue

        if status != "ok":
            update_readme(row["id"], None, status, "no_readme")
            counts[status] += 1
            continue

        clean = clean_markdown(raw)
        flags = readme_flags(raw, clean, row["language"]) if urlparse(url).netloc == "github.com" else []

        if len(flags) >= 2:
            update_readme(row["id"], clean, "ok", "filtered", "; ".join(flags))
            log.info("FILTERED  %-55s %s", url, "; ".join(flags))
            counts["filtered"] += 1
        else:
            update_readme(row["id"], clean, "ok", "readme_ready")
            counts["readme_ready"] += 1

    log.info("README stage: %s", dict(counts))
    return counts