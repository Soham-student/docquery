from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]

SearchMode = Literal["dense", "hybrid", "hybrid_rerank", "hybrid_colbert"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # Quick, and rarely busy. The backup is more capable but allows only 20 free requests a day.
    llm_model: str = "google_genai:gemini-3.5-flash-lite"
    # Used when the first model is busy, which is common on free plans. Empty turns it off.
    backup_model: str = "google_genai:gemini-3.8-flash"
    ollama_url: str = "http://127.0.0.1:11434"
    google_api_key: str = ""
    groq_api_key: str = ""
    qdrant_url: str = "http://127.0.0.1:6333"
    data_dir: Path = ROOT / "data"
    max_upload_mb: int = 20
    # A safety net against surprise costs. Every answer or set of suggestions is one request.
    daily_requests: int = 50
    search_mode: SearchMode = "hybrid_colbert"

    @property
    def private(self) -> bool:
        """Answers are written on this computer, so nothing may be sent to a cloud model."""
        return self.llm_model.startswith("ollama:")
