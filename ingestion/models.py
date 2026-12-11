from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


@dataclass
class Project:
    source: str                 # "github", "huggingface", "hackernews"
    external_id: str            # unique ID within the source, e.g. "owner/repo"
    name: str
    url: str
    description: str = ""
    stars: int = 0              # stars / likes / points, depending on the source
    language: str | None = None
    topics: list[str] = field(default_factory=list)
    created_at: str | None = None
    discussion_url: str | None = None   # e.g. the HN comments page
    forks: int = 0
    filter_reason: str | None = None    # set by the quality filter
    discovered_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    def to_dict(self) -> dict:
        return asdict(self)