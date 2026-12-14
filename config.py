"""Configuration and logging setup for Talent Market Scout AI."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    llm_provider: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    log_level: str = "INFO"
    min_job_postings: int = 15
    max_search_retries: int = 2
    api_timeout_seconds: int = 15

    @property
    def is_gemini_configured(self) -> bool:
        """Return True if a Google Gemini API key is set."""
        return bool(self.gemini_api_key and "your_gemini" not in self.gemini_api_key)

    @property
    def is_openai_configured(self) -> bool:
        """Return True if an OpenAI API key is set."""
        return bool(self.openai_api_key and "your_openai" not in self.openai_api_key)

    @property
    def active_llm_provider(self) -> str:
        """Resolve which LLM provider ('gemini' or 'openai') should be used."""
        explicit = self.llm_provider.lower()
        if explicit in {"gemini", "openai"}:
            return explicit
        return "gemini" if self.is_gemini_configured else "openai"

    @property
    def active_llm_model(self) -> str:
        """Return the model name for the active LLM provider."""
        return self.gemini_model if self.active_llm_provider == "gemini" else self.openai_model

    @property
    def is_llm_configured(self) -> bool:
        """Return True if the active LLM provider has a configured API key."""
        if self.active_llm_provider == "gemini":
            return self.is_gemini_configured
        return self.is_openai_configured

    @property
    def is_adzuna_configured(self) -> bool:
        """Return True if Adzuna credentials are set."""
        return bool(
            self.adzuna_app_id
            and self.adzuna_app_key
            and "your_adzuna" not in self.adzuna_app_id
        )


def load_settings() -> Settings:
    """Load and return application settings from environment variables."""
    load_dotenv(override=True)
    gemini_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "").strip().lower(),
        gemini_api_key=gemini_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        adzuna_app_id=os.getenv("ADZUNA_APP_ID", "").strip(),
        adzuna_app_key=os.getenv("ADZUNA_APP_KEY", "").strip(),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
    )


def setup_logging(level: str | None = None) -> None:
    """Configure root logging with a consistent timestamped format."""
    log_level_name = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    numeric_level = getattr(logging, log_level_name, logging.INFO)

    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )


def get_logger(name: str) -> logging.Logger:
    """Return a named logger instance."""
    return logging.getLogger(name)
