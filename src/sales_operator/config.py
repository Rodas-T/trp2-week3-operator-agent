"""TRP2 Week 3 Operator Agent - configuration and paths.

All settings can be overridden with environment variables. No secret values are
shipped; see ``.env.example`` and ``RULES.md``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


class ConfigurationError(RuntimeError):
    """Raised when the operator is configured unsafely or incompletely."""


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer, got {raw!r}") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number, got {raw!r}") from exc


def _env_str(name: str, default: str) -> str:
    return os.environ.get(name, default)


def workspace_root() -> Path:
    """Return the Week 3 workspace root (default: current directory)."""
    return Path(os.environ.get("OPERATOR_WORKSPACE", Path.cwd())).resolve()


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from the environment.

    ``secret_key`` is read only when ``OPERATOR_SECRET_KEY`` is set; it is never
    logged and never written to the database. If unset, HMAC-based idempotency
    keys still work using a process-local key (restarts reuse persisted keys).
    """

    workspace: Path = field(default_factory=workspace_root)
    database_path: Path = field(default_factory=lambda: workspace_root() / "data" / "operator.db")
    memory_dir: Path = field(default_factory=lambda: workspace_root() / "memory")
    traces_dir: Path = field(default_factory=lambda: workspace_root() / "traces")
    eval_dir: Path = field(default_factory=lambda: workspace_root() / "evals")

    # Safety / autonomy
    kill_switch_file: Path = field(default_factory=lambda: workspace_root() / "KILL_SWITCH")
    autonomy_level: str = field(default_factory=lambda: _env_str("OPERATOR_AUTONOMY", "supervised"))
    max_auto_followups_per_day: int = field(
        default_factory=lambda: _env_int("OPERATOR_MAX_AUTO_FOLLOWUPS_PER_DAY", 10)
    )
    max_auto_pilots_per_month: int = field(
        default_factory=lambda: _env_int("OPERATOR_MAX_AUTO_PILOTS_PER_MONTH", 3)
    )
    max_outreach_per_day: int = field(
        default_factory=lambda: _env_int("OPERATOR_MAX_OUTREACH_PER_DAY", 25)
    )

    # Model / providers
    model_provider: str = field(default_factory=lambda: _env_str("OPERATOR_MODEL_PROVIDER", "mock"))
    model_name: str = field(default_factory=lambda: _env_str("OPERATOR_MODEL_NAME", "mock-northbridge-v1"))
    allow_paid_models: bool = field(
        default_factory=lambda: _env_flag("OPERATOR_ALLOW_PAID_MODELS", False)
    )

    # Integrations (all opt-in; credentials come from environment only)
    sim_hours_enabled: bool = field(
        default_factory=lambda: _env_flag("OPERATOR_SIM_HOURS_ENABLED", False)
    )
    sim_hours_api_base_url: str = field(
        default_factory=lambda: _env_str("OPERATOR_SIM_HOURS_API_BASE_URL", "")
    )
    sim_hours_api_token_env: str = field(
        default_factory=lambda: _env_str("OPERATOR_SIM_HOURS_API_TOKEN_ENV", "SIM_HOURS_API_TOKEN")
    )

    # Runtime
    request_timeout_seconds: int = field(
        default_factory=lambda: _env_int("OPERATOR_REQUEST_TIMEOUT_SECONDS", 30)
    )
    max_model_retries: int = field(
        default_factory=lambda: _env_int("OPERATOR_MAX_MODEL_RETRIES", 2)
    )
    retry_backoff_seconds: float = field(
        default_factory=lambda: _env_float("OPERATOR_RETRY_BACKOFF_SECONDS", 1.0)
    )

    @classmethod
    def from_env(cls) -> "Settings":
        return cls()

    def ensure_dirs(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        self.eval_dir.mkdir(parents=True, exist_ok=True)

    @property
    def secret_key(self) -> str | None:
        """Optional process secret. Never logged; used only for HMAC keys."""
        return os.environ.get("OPERATOR_SECRET_KEY") or None


def load_settings() -> Settings:
    settings = Settings.from_env()
    if settings.autonomy_level not in {"supervised", "assist", "full"}:
        raise ConfigurationError(
            f"OPERATOR_AUTONOMY must be one of supervised/assist/full, got {settings.autonomy_level!r}"
        )
    if settings.allow_paid_models and settings.model_provider.lower() in {"openai", "anthropic", "azure", "google"}:
        raise ConfigurationError(
            "Paid model providers are disabled by policy. Set OPERATOR_ALLOW_PAID_MODELS only "
            "after explicit owner approval; this project ships offline/mock only."
        )
    settings.ensure_dirs()
    return settings