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


def _get_config_value(key: str, default: str = "") -> str:
    """Read a configuration value from environment variables, falling back to Streamlit secrets."""
    env_val = os.getenv(key)
    if env_val is not None and env_val.strip():
        return env_val.strip()

    try:
        import streamlit as st
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        if get_script_run_ctx() is not None:
            secret_val = st.secrets.get(key)
            if secret_val is not None and str(secret_val).strip():
                return str(secret_val).strip()
    except Exception:
        pass

    return default


def load_settings() -> Settings:
    """Load and return application settings from environment variables or Streamlit secrets."""
    load_dotenv(override=True)
    gemini_key = _get_config_value("GEMINI_API_KEY") or _get_config_value("GOOGLE_API_KEY")
    return Settings(
        llm_provider=_get_config_value("LLM_PROVIDER").lower(),
        gemini_api_key=gemini_key,
        gemini_model=_get_config_value("GEMINI_MODEL", "gemini-3.5-flash-lite") or "gemini-3.5-flash-lite",
        openai_api_key=_get_config_value("OPENAI_API_KEY"),
        openai_model=_get_config_value("OPENAI_MODEL", "gpt-4o-mini") or "gpt-4o-mini",
        adzuna_app_id=_get_config_value("ADZUNA_APP_ID"),
        adzuna_app_key=_get_config_value("ADZUNA_APP_KEY"),
        log_level=_get_config_value("LOG_LEVEL", "INFO").upper() or "INFO",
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
