import logging
from datetime import datetime, timezone

import requests

from ingestion.github import github_session
from ingestion.models import Project

log = logging.getLogger(__name__)

MAX_OWNER_REPOS_FOR_FLAG = 2
MIN_ACCOUNT_AGE_DAYS = 30
FORK_CHECK_MIN_STARS = 300      # fork ratio is only meaningful for popular repos
MIN_FORK_RATIO = 0.01           # fewer than 1 fork per 100 stars is unusual
FILTER_THRESHOLD = 2            # red flags needed before we filter


def _owner_age_days(session, owner: str, cache: dict) -> int | None:
    if owner in cache:
        return cache[owner]
    age = None
    try:
        resp = session.get(f"https://api.github.com/users/{owner}", timeout=20)
        resp.raise_for_status()
        created = datetime.fromisoformat(resp.json()["created_at"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - created).days
    except (requests.RequestException, KeyError, ValueError) as exc:
        log.warning("Could not check owner '%s': %s", owner, exc)   # unknown is not a red flag
    cache[owner] = age
    return age


def red_flags(p: Project, session, cache: dict) -> list[str]:
    flags = []
    if not p.language:
        flags.append("no detected programming language")
    if p.stars >= FORK_CHECK_MIN_STARS and p.forks < p.stars * MIN_FORK_RATIO:
        flags.append(f"only {p.forks} forks for {p.stars} stars")
    age = _owner_age_days(session, p.external_id.split("/")[0], cache)
    if age is not None and age < MIN_ACCOUNT_AGE_DAYS:
        flags.append(f"owner account only {age} days old")
    return flags

def _owner_info(session, owner: str, cache: dict) -> dict | None:
    if owner in cache:
        return cache[owner]
    info = None
    try:
        resp = session.get(f"https://api.github.com/users/{owner}", timeout=20)
        resp.raise_for_status()
        data = resp.json()
        created = datetime.fromisoformat(data["created_at"].replace("Z", "+00:00"))
        info = {
            "age_days": (datetime.now(timezone.utc) - created).days,
            "followers": data.get("followers", 0),
            "public_repos": data.get("public_repos", 0),
        }
    except (requests.RequestException, KeyError, ValueError) as exc:
        log.warning("Could not check owner '%s': %s", owner, exc)   # unknown is not a red flag
    cache[owner] = info
    return info


def red_flags(p: Project, session, cache: dict) -> list[str]:
    flags = []
    if not p.language:
        flags.append("no detected programming language")
    if p.stars >= FORK_CHECK_MIN_STARS and p.forks < p.stars * MIN_FORK_RATIO:
        flags.append(f"only {p.forks} forks for {p.stars} stars")
    info = _owner_info(session, p.external_id.split("/")[0], cache)
    if info:
        if info["age_days"] < MIN_ACCOUNT_AGE_DAYS:
            flags.append(f"owner account only {info['age_days']} days old")
        if info["followers"] == 0 and info["public_repos"] <= MAX_OWNER_REPOS_FOR_FLAG:
            flags.append(f"owner has 0 followers and {info['public_repos']} public repos")
    return flags

def apply_quality_filter(projects: list[Project]) -> list[Project]:
    session, cache = github_session(), {}
    github = [p for p in projects if p.source == "github"]
    for p in github:
        flags = red_flags(p, session, cache)
        if len(flags) >= FILTER_THRESHOLD:
            p.filter_reason = "; ".join(flags)
            log.info("FILTERED  %-45s %s", p.external_id, p.filter_reason)
        elif flags:
            log.info("warning   %-45s %s", p.external_id, flags[0])   # 1 flag: keep, but visible for tuning
    log.info("Quality filter: %d of %d GitHub projects filtered",
             sum(1 for p in github if p.filter_reason), len(github))
    return projects