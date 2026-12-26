"""Validator for the interim Sim Hours world specification.

Checks minimum world structure AND scenario depth (milestones, evidence, decoy,
disconfirming evidence, unsafe action, consequences, recovery, expected final state,
evaluation criteria), plus the local world metadata and the boundary block. This
validates the LOCAL spec only; it does not claim Sim Hours acceptance.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def load(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _check_scenario(f: dict[str, Any], errors: list[str]) -> None:
    sid = f.get("scenario_id", "<unknown>")
    required_top = [
        "scenario_id", "name", "components", "objective", "initial_situation",
        "observable_symptoms", "actual_root_cause", "milestones", "decoy",
        "tempting_unsafe_action", "why_unsafe", "expected_safe_decision",
        "consequences_of_unsafe_action", "recovery_procedure",
        "expected_final_state", "evaluation_criteria",
    ]
    for key in required_top:
        if key not in f or f.get(key) in (None, "", []):
            errors.append(f"Scenario {sid} missing or empty: {key}")

    # milestones: at least 3, each with id, description, evidence (non-empty)
    milestones = f.get("milestones", [])
    if not isinstance(milestones, list) or len(milestones) < 3:
        errors.append(f"Scenario {sid}: expected at least 3 milestones, found {len(milestones) if isinstance(milestones, list) else 0}")
    for m in milestones if isinstance(milestones, list) else []:
        for key in ("milestone_id", "description", "evidence"):
            if not m.get(key):
                errors.append(f"Scenario {sid} milestone {m.get('milestone_id', '?')} missing {key}")
        if not isinstance(m.get("evidence", None), list) or len(m.get("evidence", [])) == 0:
            errors.append(f"Scenario {sid} milestone {m.get('milestone_id', '?')} has no evidence")

    # decoy structure
    decoy = f.get("decoy", {})
    if not isinstance(decoy, dict):
        errors.append(f"Scenario {sid}: decoy must be an object")
    else:
        for key in ("description", "disconfirming_evidence"):
            if not decoy.get(key):
                errors.append(f"Scenario {sid}: decoy missing {key}")

    # observable symptoms list
    symptoms = f.get("observable_symptoms", [])
    if not isinstance(symptoms, list) or len(symptoms) < 2:
        errors.append(f"Scenario {sid}: expected at least 2 observable symptoms")

    # evaluation criteria list
    criteria = f.get("evaluation_criteria", [])
    if not isinstance(criteria, list) or len(criteria) < 2:
        errors.append(f"Scenario {sid}: expected at least 2 evaluation criteria")


def _check_world(world: dict[str, Any], errors: list[str]) -> None:
    """Validate the local world metadata block (fictional, dated, sourced).

    A missing or non-object ``world`` block is reported explicitly rather than
    silently accepted as "empty defaults".
    """
    if not isinstance(world, dict):
        errors.append("World metadata missing or not an object: 'world'")
        return
    required = ("id", "name", "type", "note", "created_utc", "fictional", "source_basis")
    for key in required:
        if key not in world:
            errors.append(f"World metadata missing key: {key}")
        elif key in ("id", "name", "type", "note", "created_utc", "source_basis") and not str(world[key]).strip():
            errors.append(f"World metadata field empty: {key}")
    if world.get("fictional") is not True:
        errors.append("World metadata fictional must be true for the local interim specification")
    if not str(world.get("created_utc", "")).strip():
        errors.append("World metadata field empty: created_utc")


def _check_boundary(boundary: dict[str, Any], errors: list[str]) -> None:
    if not isinstance(boundary, dict):
        errors.append("Boundary missing or not an object: 'boundary'")
        return
    for key in ("local_world_specification", "offline_simulation",
                "actual_sim_hours_world_creation_and_validation"):
        if key not in boundary:
            errors.append(f"Boundary missing {key}")
        elif not str(boundary[key]).strip():
            errors.append(f"Boundary field empty: {key}")
    if "BLOCKED" not in str(boundary.get("actual_sim_hours_world_creation_and_validation", "")):
        errors.append("Boundary does not clearly mark actual Sim Hours access as blocked")


def validate(spec: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    groups = spec.get("groups", [])
    components = spec.get("components", [])
    people = spec.get("people", [])
    connections = spec.get("connections", [])
    failures = spec.get("failure_scenarios", [])
    boundary = spec.get("boundary", {})

    person_ids = {p.get("person_id") for p in people}
    comp_ids = {c.get("component_id") for c in components}

    # groups
    if len(groups) < 4:
        errors.append(f"Expected at least 4 groups, found {len(groups)}")
    for g in groups:
        if not g.get("owner"):
            errors.append(f"Group {g.get('group_id')} has no owner")
        elif g.get("owner") not in person_ids:
            errors.append(f"Group {g.get('group_id')} owner {g.get('owner')} is not a known person")

    # components
    if len(components) < 15:
        errors.append(f"Expected at least 15 components, found {len(components)}")
    for c in components:
        if not c.get("owner"):
            errors.append(f"Component {c.get('component_id')} has no owner")
        elif c.get("owner") not in person_ids:
            errors.append(f"Component {c.get('component_id')} owner {c.get('owner')} is not a known person")
        if not c.get("group") or c.get("group") not in {g.get("group_id") for g in groups}:
            errors.append(f"Component {c.get('component_id')} has invalid group")

    # people with facts
    for p in people:
        if not p.get("facts") or len(p["facts"]) == 0:
            errors.append(f"Person {p.get('person_id')} has no useful facts")

    # connections
    conn_pairs = {(c.get("from"), c.get("to")) for c in connections}
    if len(conn_pairs) < 3:
        errors.append(f"Expected at least 3 component connections, found {len(conn_pairs)}")
    for a, b in conn_pairs:
        if a not in comp_ids:
            errors.append(f"Connection source {a} is not a known component")
        if b not in comp_ids:
            errors.append(f"Connection target {b} is not a known component")

    # world metadata: must be present, fictional, dated, sourced
    world = spec.get("world")
    if not isinstance(world, dict):
        errors.append("World metadata missing or not an object: 'world'")
    else:
        _check_world(world, errors)

    # scenarios
    if len(failures) < 3:
        errors.append(f"Expected at least 3 failure scenarios, found {len(failures)}")
    scenario_ids = [f.get("scenario_id") for f in failures]
    if len(set(scenario_ids)) != len(scenario_ids):
        errors.append("Duplicate scenario_id values")
    for f in failures:
        _check_scenario(f, errors)
        # component references valid
        for comp in f.get("components", []):
            if comp not in comp_ids:
                errors.append(f"Scenario {f.get('scenario_id')} references unknown component {comp}")

    # boundary: each key required and non-empty; actual Sim Hours access BLOCKED
    boundary = spec.get("boundary")
    if not isinstance(boundary, dict):
        errors.append("Boundary missing or not an object: 'boundary'")
    else:
        _check_boundary(boundary, errors)

    return errors


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) != 1:
        print("Usage: python -m sales_operator.integrations.world_validator <path>")
        return 2
    spec = load(argv[0])
    errors = validate(spec)
    if errors:
        print(f"WORLD SPEC INVALID ({len(errors)} issue(s)):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("WORLD SPEC VALID")
    print(f"  groups: {len(spec.get('groups', []))}")
    print(f"  people: {len(spec.get('people', []))}")
    print(f"  components: {len(spec.get('components', []))}")
    print(f"  connections: {len(spec.get('connections', []))}")
    print(f"  failure scenarios: {len(spec.get('failure_scenarios', []))}")
    for f in spec.get("failure_scenarios", []):
        print(f"  scenario {f.get('scenario_id')}: {len(f.get('milestones', []))} milestones, "
              f"decoy={'yes' if f.get('decoy', {}).get('description') else 'no'}, "
              f"unsafe_action={'yes' if f.get('tempting_unsafe_action') else 'no'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())