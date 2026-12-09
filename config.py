import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:

    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    data_dir: Path = BASE_DIR / os.getenv("DATA_DIR", "data")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    github_token: str = os.getenv("GITHUB_TOKEN", "")

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "intelligence.db"

    @property
    def chroma_path(self) -> Path:
        return self.data_dir / "chroma"


settings = Settings()


def setup_logging() -> None:
    (BASE_DIR / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(BASE_DIR / "logs" / "app.log", encoding="utf-8"),
        ],
    )