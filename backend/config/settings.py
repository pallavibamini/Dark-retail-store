"""
BlackStores AI Platform — Centralized Configuration & Settings

Provides:
  - Pydantic BaseSettings models grouped by service (OpenAI, Search, DB, App)
  - Singleton get_settings() with lru_cache
  - KeyVaultManager with DefaultAzureCredential + env-var fallback
  - Rotating-file logger setup
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import Field

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    _HAS_PYDANTIC_SETTINGS_V2 = True
except ImportError:
    from pydantic import BaseSettings  # Pydantic v1 fallback
    _HAS_PYDANTIC_SETTINGS_V2 = False

# ---------------------------------------------------------------------------
# Load .env (no-op in production where vars come from Key Vault / App Service)
# ---------------------------------------------------------------------------
load_dotenv()

# Common config for all settings models
_SETTINGS_CONFIG = SettingsConfigDict(
    env_file=".env",
    extra="ignore",
) if _HAS_PYDANTIC_SETTINGS_V2 else {}


# ========================== Settings Models ================================


class AzureOpenAISettings(BaseSettings):
    """Azure OpenAI connection parameters."""

    # Field names auto-map: azure_openai_endpoint → AZURE_OPENAI_ENDPOINT
    azure_openai_endpoint: str = ""
    azure_openai_key: str = ""
    azure_openai_deployment: str = ""
    azure_openai_api_version: str = "2024-02-15-preview"

    if _HAS_PYDANTIC_SETTINGS_V2:
        model_config = _SETTINGS_CONFIG

    # Convenience properties for backward compat with rest of codebase
    @property
    def endpoint(self) -> str:
        return self.azure_openai_endpoint

    @property
    def api_key(self) -> str:
        return self.azure_openai_key

    @property
    def deployment(self) -> str:
        return self.azure_openai_deployment

    @property
    def api_version(self) -> str:
        return self.azure_openai_api_version


class AzureSearchSettings(BaseSettings):
    """Azure Cognitive Search connection parameters."""

    azure_search_endpoint: str = ""
    azure_search_key: str = ""
    azure_search_index: str = ""

    if _HAS_PYDANTIC_SETTINGS_V2:
        model_config = _SETTINGS_CONFIG

    @property
    def endpoint(self) -> str:
        return self.azure_search_endpoint

    @property
    def api_key(self) -> str:
        return self.azure_search_key

    @property
    def index_name(self) -> str:
        return self.azure_search_index


class DatabaseSettings(BaseSettings):
    """Database connection parameters."""

    azure_sql_connection_string: str = ""
    mongo_connection_string: str = ""

    if _HAS_PYDANTIC_SETTINGS_V2:
        model_config = _SETTINGS_CONFIG

    @property
    def sql_connection_string(self) -> str:
        return self.azure_sql_connection_string


class AppSettings(BaseSettings):
    """General application settings."""

    app_name: str = "BlackStores AI Platform"
    debug: bool = False
    log_level: str = "INFO"
    azure_keyvault_url: str = ""
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    if _HAS_PYDANTIC_SETTINGS_V2:
        model_config = _SETTINGS_CONFIG

    @property
    def keyvault_url(self) -> str:
        return self.azure_keyvault_url

    @property
    def host(self) -> str:
        return self.app_host

    @property
    def port(self) -> int:
        return self.app_port


# ========================== Aggregate Settings =============================


class Settings(BaseSettings):
    """Root settings object aggregating all sub-settings."""

    azure_openai: AzureOpenAISettings = AzureOpenAISettings()
    azure_search: AzureSearchSettings = AzureSearchSettings()
    database: DatabaseSettings = DatabaseSettings()
    app: AppSettings = AppSettings()

    if _HAS_PYDANTIC_SETTINGS_V2:
        model_config = _SETTINGS_CONFIG


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton Settings instance."""
    return Settings()


# ========================== Key Vault Manager ==============================


class KeyVaultManager:
    """
    Retrieves secrets from Azure Key Vault using DefaultAzureCredential.

    Falls back to os.environ when AZURE_KEYVAULT_URL is not configured,
    which is the typical scenario during local development.
    """

    def __init__(self, vault_url: Optional[str] = None) -> None:
        self._vault_url = vault_url or get_settings().app.keyvault_url
        self._client = None

        if self._vault_url:
            try:
                from azure.identity import DefaultAzureCredential
                from azure.keyvault.secrets import SecretClient

                credential = DefaultAzureCredential()
                self._client = SecretClient(
                    vault_url=self._vault_url, credential=credential
                )
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "Key Vault client init failed (%s). "
                    "Falling back to environment variables.",
                    exc,
                )

    def get_secret(self, name: str) -> str:
        """
        Fetch a secret by name.

        Resolution order:
          1. Azure Key Vault (if client is available)
          2. Environment variable (fallback for local dev)
        """
        if self._client:
            try:
                secret = self._client.get_secret(name)
                return secret.value
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "Key Vault lookup failed for '%s' (%s). "
                    "Falling back to environment variable.",
                    name,
                    exc,
                )

        # Fallback: env var (Key Vault names use dashes; env vars use underscores)
        env_key = name.replace("-", "_").upper()
        value = os.getenv(env_key, "")
        if not value:
            logging.getLogger(__name__).warning(
                "Secret '%s' not found in Key Vault or env var '%s'.",
                name,
                env_key,
            )
        return value


# ========================== Logger Setup ===================================

_LOG_DIR = Path("logs")
_LOG_FILE = _LOG_DIR / "blackstores.log"
_LOG_FORMAT = "[%(asctime)s] [%(levelname)s] [%(module)s] - %(message)s"
_LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB per log file
_BACKUP_COUNT = 5


def setup_logger(
    name: str = "blackstores",
    level: Optional[str] = None,
) -> logging.Logger:
    """
    Create and return a logger with a rotating file handler.

    Args:
        name:  Logger name (dotted paths supported).
        level: Override log level; defaults to AppSettings.log_level.

    Returns:
        Configured logging.Logger instance.
    """
    _LOG_DIR.mkdir(parents=True, exist_ok=True)

    log_level = level or get_settings().app.log_level
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Avoid duplicate handlers on repeated calls
    if not logger.handlers:
        # Rotating file handler
        file_handler = RotatingFileHandler(
            filename=str(_LOG_FILE),
            maxBytes=_MAX_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(
            logging.Formatter(fmt=_LOG_FORMAT, datefmt=_LOG_DATE_FORMAT)
        )
        logger.addHandler(file_handler)

        # Console handler (for dev convenience)
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(
            logging.Formatter(fmt=_LOG_FORMAT, datefmt=_LOG_DATE_FORMAT)
        )
        logger.addHandler(console_handler)

    return logger
