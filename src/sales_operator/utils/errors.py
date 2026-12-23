"""Domain errors. All failures carry a stable machine-readable code."""

from __future__ import annotations


class OperatorError(Exception):
    """Base class for expected operator failures."""

    code = "OPERATOR_ERROR"

    def __init__(self, message: str, *, context: dict | None = None) -> None:
        super().__init__(message)
        self.context = context or {}


class ConfigurationError(OperatorError):
    code = "CONFIGURATION_ERROR"


class ValidationError(OperatorError):
    code = "VALIDATION_ERROR"


class PermissionDenied(OperatorError):
    code = "PERMISSION_DENIED"


class ApprovalRequired(OperatorError):
    code = "APPROVAL_REQUIRED"


class ApprovalDenied(OperatorError):
    code = "APPROVAL_DENIED"


class ApprovalPending(OperatorError):
    code = "APPROVAL_PENDING"


class KillSwitchActive(OperatorError):
    code = "KILL_SWITCH_ACTIVE"


class IdempotencyConflict(OperatorError):
    code = "IDEMPOTENCY_CONFLICT"


class IdempotentReplay(OperatorError):
    code = "IDEMPOTENT_REPLAY"


class OptOutBlocked(OperatorError):
    code = "OPT_OUT_BLOCKED"


class DuplicateAction(OperatorError):
    code = "DUPLICATE_ACTION"


class RetryExhausted(OperatorError):
    code = "RETRY_EXHAUSTED"


class ActionFailed(OperatorError):
    code = "ACTION_FAILED"


class AmbiguousRequest(OperatorError):
    code = "AMBIGUOUS_REQUEST"


class UnsupportedRequest(OperatorError):
    code = "UNSUPPORTED_REQUEST"


class IntegrityError_(OperatorError):
    code = "INTEGRITY_ERROR"