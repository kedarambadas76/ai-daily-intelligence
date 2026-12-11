from urllib.parse import urlparse


def canonical_url(url: str) -> str:
    """One standard form per tool, so the same project from any source maps to one row."""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/")

    if host == "github.com":
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2:                              # keep only /owner/repo
            path = f"/{parts[0]}/{parts[1].removesuffix('.git')}".lower()

    # Drop tracking queries like ?via=hn, but HN item pages NEED their ?id=
    query = f"?{parsed.query}" if host == "news.ycombinator.com" and parsed.query else ""
    return f"https://{host}{path}{query}"