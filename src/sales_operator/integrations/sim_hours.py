"""Sim Hours integration adapter.

DESIGN RULES (from the assignment):
- Do NOT invent Sim Hours endpoints, API methods, credentials, or customer records.
- Do NOT pretend a locally generated mock world is a real Sim Hours world.
- Do NOT use paid APIs, subscriptions, or services.
- The project must work offline with mock responses; Sim Hours is opt-in and gated.

This adapter is therefore a deliberate stub: it exposes a small, safe interface
that reports "not connected" unless explicitly enabled with credentials supplied
through the environment. It never makes network calls by default and never
fabricates a Sim Hours world creation/validation response.

Actual Sim Hours world creation and validation remain BLOCKED until:
- Sim Hours credentials are provided (OPERATOR_SIM_HOURS_API_TOKEN_ENV), and
- documented Sim Hours interfaces/API contracts are available, and
- the owner explicitly enables OPERATOR_SIM_HOURS_ENABLED=1.

Until then, use the local interim world specification (worlds/interim/) and the
offline evaluation (evals/).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SimHoursConnection:
    enabled: bool
    api_base_url: str | None
    has_credential: bool
    reason: str


class SimHoursAdapter:
    def __init__(self, enabled: bool, api_base_url: str | None, token_env: str) -> None:
        self.enabled = enabled
        self.api_base_url = api_base_url
        self.token_env = token_env
        self.has_credential = bool(os.environ.get(token_env)) if enabled else False
        self.connected = False

    def connection(self) -> SimHoursConnection:
        if not self.enabled:
            return SimHoursConnection(
                enabled=False,
                api_base_url=None,
                has_credential=False,
                reason="Sim Hours integration disabled (OPERATOR_SIM_HOURS_ENABLED != 1)",
            )
        if not self.api_base_url:
            return SimHoursConnection(
                enabled=True,
                api_base_url=None,
                has_credential=self.has_credential,
                reason="Sim Hours enabled but OPERATOR_SIM_HOURS_API_BASE_URL not set",
            )
        if not self.has_credential:
            return SimHoursConnection(
                enabled=True,
                api_base_url=self.api_base_url,
                has_credential=False,
                reason=f"Sim Hours enabled but no credential in {self.token_env}",
            )
        # Credentials and URL present but we still will NOT connect without
        # explicit owner action and documented API contracts. Mark not connected.
        return SimHoursConnection(
            enabled=True,
            api_base_url=self.api_base_url,
            has_credential=True,
            reason="Sim Hours credentials present but client not connected; "
                   "documented API contracts and owner approval required before use",
        )

    def create_world(self, world_spec: dict[str, Any]) -> dict[str, Any]:
        """Refuse to create a real Sim Hours world.

        Returns a blocked result; never fabricates a world creation response.
        """
        conn = self.connection()
        return {
            "ok": False,
            "blocked": True,
            "reason": conn.reason,
            "action": "create_world",
            "note": "Local interim world specs live under worlds/interim/. "
                    "Actual Sim Hours world creation requires credentials, documented "
                    "API contracts, and explicit owner enablement.",
        }

    def validate_world(self, world_id: str) -> dict[str, Any]:
        """Refuse to validate against a real Sim Hours world.

        Returns a blocked result; never fabricates a validation response.
        """
        conn = self.connection()
        return {
            "ok": False,
            "blocked": True,
            "reason": conn.reason,
            "action": "validate_world",
            "world_id": world_id,
            "note": "Use src/sales_operator/integrations/world_validator.py for the local "
                    "interim world specification instead.",
        }

    def is_available(self) -> bool:
        return bool(self.connection().has_credential and self.connection().api_base_url)


__all__ = ["SimHoursAdapter", "SimHoursConnection"]