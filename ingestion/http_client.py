import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def build_session(headers: dict | None = None) -> requests.Session:
    retry = Retry(
        total=3,                                    # up to 3 retries
        backoff_factor=1.5,                         # wait 1.5s, 3s, 6s between them
        status_forcelist=(429, 500, 502, 503, 504), # retry only on temporary errors
        allowed_methods=("GET",),
        respect_retry_after_header=True,            # obey the server's "wait N seconds"
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": "ai-daily-intelligence/0.1"})  # GitHub requires a User-Agent
    if headers:
        session.headers.update(headers)
    return session