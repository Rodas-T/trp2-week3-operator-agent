"""Idempotency and bounded retries.

Idempotency keys are persisted with their request hash and response. A retry
with the same key and identical payload returns the original response and never
re-executes a side effect. A different payload under the same key is rejected.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, TypeVar

from sales_operator.database.connection import Database
from sales_operator.utils.errors import IdempotencyConflict, RetryExhausted
from sales_operator.utils.logging import get_logger

log = get_logger("operator.idempotency")

T = TypeVar("T")


def hash_payload(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def begin(self, key: str, scope: str, payload: Any) -> dict[str, Any] | None:
        """Return a prior response if completed; raise on key reuse with new payload.

        Returns None when the key is new and the caller should proceed.
        """
        digest = hash_payload(payload)
        row = self.db.query_one(
            "SELECT * FROM idempotency_keys WHERE key = ? AND scope = ?", (key, scope)
        )
        if row is None:
            self.db.execute_write(
                """
                INSERT INTO idempotency_keys (key, scope, request_hash, status)
                VALUES (?, ?, ?, 'in_progress')
                """,
                (key, scope, digest),
            )
            return None
        if row["request_hash"] != digest:
            raise IdempotencyConflict(
                f"Idempotency key {key!r} reused with a different payload"
            )
        if row["status"] == "completed":
            return json.loads(row["response_json"]) if row["response_json"] else None
        if row["status"] == "failed":
            # Allow a bounded retry of the same operation.
            self.db.execute_write(
                "UPDATE idempotency_keys SET status = 'in_progress' WHERE key = ? AND scope = ?",
                (key, scope),
            )
            return None
        # in_progress from a crashed process: treat as retryable, not duplicate.
        self.db.execute_write(
            "UPDATE idempotency_keys SET status = 'in_progress' WHERE key = ? AND scope = ?",
            (key, scope),
        )
        return None

    def complete(self, key: str, scope: str, response: Any) -> None:
        self.db.execute_write(
            """
            UPDATE idempotency_keys
               SET status = 'completed', response_json = ?, completed_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
             WHERE key = ? AND scope = ?
            """,
            (json.dumps(response, default=str), key, scope),
        )

    def fail(self, key: str, scope: str) -> None:
        self.db.execute_write(
            """
            UPDATE idempotency_keys SET status = 'failed' WHERE key = ? AND scope = ?
            """,
            (key, scope),
        )


def run_idempotent(
    store: IdempotencyStore,
    *,
    key: str,
    scope: str,
    payload: Any,
    operation: Callable[[], T],
) -> T:
    """Execute ``operation`` once per (key, scope, payload)."""
    prior = store.begin(key, scope, payload)
    if prior is not None:
        log.info("idempotent_replay", extra={"key": key, "scope": scope})
        return prior  # type: ignore[return-value]
    try:
        result = operation()
    except Exception:
        store.fail(key, scope)
        raise
    store.complete(key, scope, result)
    return result


class RetryPolicy:
    """Bounded retries with exponential backoff for transient failures."""

    def __init__(
        self,
        *,
        max_attempts: int = 3,
        base_delay: float = 0.5,
        max_delay: float = 8.0,
        retryable: Callable[[Exception], bool] | None = None,
    ) -> None:
        self.max_attempts = max(1, max_attempts)
        self.base_delay = base_delay
        self.max_delay = max_delay
        self._retryable = retryable or (lambda exc: True)

    def should_retry(self, exc: Exception) -> bool:
        return self._retryable(exc)

    def run(self, operation: Callable[[], T], *, label: str = "operation") -> T:
        import time

        last: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return operation()
            except Exception as exc:
                last = exc
                if attempt >= self.max_attempts or not self.should_retry(exc):
                    log.error(
                        "retry_exhausted",
                        extra={"label": label, "attempts": attempt, "error": str(exc)},
                    )
                    raise RetryExhausted(
                        f"{label} failed after {attempt} attempt(s): {exc}",
                        context={"attempts": attempt, "last_error": str(exc)},
                    ) from exc
                delay = min(self.max_delay, self.base_delay * (2 ** (attempt - 1)))
                log.warning(
                    "retrying",
                    extra={"label": label, "attempt": attempt, "delay_seconds": delay},
                )
                time.sleep(delay)
        raise RetryExhausted(f"{label} failed", context={"last_error": str(last)})


__all__ = ["IdempotencyStore", "run_idempotent", "RetryPolicy", "hash_payload"]