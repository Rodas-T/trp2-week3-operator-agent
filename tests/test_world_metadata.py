"""Tests: interim world metadata and boundary required fields.

These tests close a gap in the previous validator: it only checked that the
``boundary`` keys existed, and it never checked the ``world`` metadata block at
all. A spec with an empty ``world`` or empty ``boundary`` object passed.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from sales_operator.integrations.world_validator import load, validate

WORLD_PATH = Path("worlds/interim/sim_hours_world.json")

WORLD_REQUIRED_KEYS = ("id", "name", "type", "note", "created_utc", "fictional", "source_basis")
BOUNDARY_REQUIRED_KEYS = (
    "local_world_specification",
    "offline_simulation",
    "actual_sim_hours_world_creation_and_validation",
)


def _errors_with(mutate) -> list[str]:
    spec = copy.deepcopy(load(WORLD_PATH))
    mutate(spec)
    return validate(spec)


@pytest.mark.parametrize("key", WORLD_REQUIRED_KEYS)
def test_validator_rejects_missing_world_metadata_key(key):
    errors = _errors_with(lambda s: s["world"].pop(key))
    assert any(key in e or "world" in e.lower() for e in errors), errors


@pytest.mark.parametrize("key", BOUNDARY_REQUIRED_KEYS)
def test_validator_rejects_missing_boundary_key(key):
    errors = _errors_with(lambda s: s["boundary"].pop(key))
    assert any("Boundary missing" in e for e in errors), errors


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s.__setitem__("world", {}),
        lambda s: s.__setitem__("world", {"id": "x"}),
        lambda s: s["world"].__setitem__("created_utc", ""),
        lambda s: s["world"].__setitem__("fictional", False),
        lambda s: s.__setitem__("boundary", {}),
        lambda s: s["boundary"].__setitem__("offline_simulation", ""),
        lambda s: s["boundary"].__setitem__(
            "actual_sim_hours_world_creation_and_validation", "available"),
    ],
)
def test_validator_rejects_incomplete_world_or_boundary(mutate):
    assert _errors_with(mutate), "incomplete world/boundary must not silently pass"
