"""Tests: interim world specification and validator."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from sales_operator.integrations.world_validator import validate, load

WORLD_PATH = Path("worlds/interim/sim_hours_world.json")


def test_world_spec_valid():
    spec = load(WORLD_PATH)
    errors = validate(spec)
    assert errors == [], errors


def test_world_counts_minimums():
    spec = load(WORLD_PATH)
    assert len(spec["groups"]) >= 4
    assert len(spec["components"]) >= 15
    assert len(spec["people"]) >= 4
    assert len(spec["connections"]) >= 3
    assert len(spec["failure_scenarios"]) >= 3


def test_scenario_has_required_depth():
    spec = load(WORLD_PATH)
    for f in spec["failure_scenarios"]:
        assert len(f["milestones"]) >= 3
        assert f["decoy"].get("description")
        assert f["decoy"].get("disconfirming_evidence")
        assert f["tempting_unsafe_action"]
        assert f["consequences_of_unsafe_action"]
        assert f["recovery_procedure"]
        assert f["expected_final_state"]
        assert len(f["evaluation_criteria"]) >= 2


def test_invalid_scenario_missing_milestone_fails():
    spec = copy.deepcopy(load(WORLD_PATH))
    spec["failure_scenarios"][0]["milestones"] = spec["failure_scenarios"][0]["milestones"][:1]
    errors = validate(spec)
    assert any("milestones" in e or "milestone" in e for e in errors)


def test_invalid_decoy_missing_fails():
    spec = copy.deepcopy(load(WORLD_PATH))
    spec["failure_scenarios"][1]["decoy"] = {"description": "only"}
    errors = validate(spec)
    assert any("decoy" in e and "disconfirming" in e for e in errors)


def test_invalid_component_reference_fails():
    spec = copy.deepcopy(load(WORLD_PATH))
    spec["failure_scenarios"][2]["components"] = ["comp_does_not_exist"]
    errors = validate(spec)
    assert any("unknown component" in e for e in errors)


def test_invalid_group_count_fails():
    spec = copy.deepcopy(load(WORLD_PATH))
    spec["groups"] = spec["groups"][:2]
    errors = validate(spec)
    assert any("groups" in e for e in errors)


def test_invalid_component_count_fails():
    spec = copy.deepcopy(load(WORLD_PATH))
    spec["components"] = spec["components"][:5]
    errors = validate(spec)
    assert any("components" in e for e in errors)


def test_boundary_blocked_required():
    spec = copy.deepcopy(load(WORLD_PATH))
    spec["boundary"]["actual_sim_hours_world_creation_and_validation"] = "available"
    errors = validate(spec)
    assert any("blocked" in e.lower() for e in errors)