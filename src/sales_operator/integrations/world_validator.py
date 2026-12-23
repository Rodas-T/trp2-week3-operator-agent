"""Validator for the interim Sim Hours world specification.

Checks the required structure without pretending this is a real Sim Hours world:
- at least 4 groups, each with an owner
- at least 15 components, each with an owner
- people with useful facts
- connections between relevant components
- at least 3 deliberately designed failure scenarios
- clear boundary separating local spec / offline simulation / actual Sim Hours

Usage (PowerShell):
    $env:PYTHONPATH="src"; python -m sales_operator.integrations.world_validator worlds/interim/sim_hours_world.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def load(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate(spec: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    world = spec.get("world", {})
    groups = spec.get("groups", [])
    components = spec.get("components", [])
    people = spec.get("people", [])
    connections = spec.get("connections", [])
    failures = spec.get("failure_scenarios", [])
    boundary = spec.get("boundary", {})

    owner_ids = {g.get("owner") for g in groups if g.get("owner")}
    person_ids = {p.get("person_id") for p in people}
    comp_ids = {c.get("component_id") for c in components}

    # 4+ groups with owners
    if len(groups) < 4:
        errors.append(f"Expected at least 4 groups, found {len(groups)}")
    for g in groups:
        if not g.get("owner"):
            errors.append(f"Group {g.get('group_id')} has no owner")
        if g.get("owner") not in person_ids:
            errors.append(f"Group {g.get('group_id')} owner {g.get('owner')} is not a known person")

    # 15+ components with owners
    if len(components) < 15:
        errors.append(f"Expected at least 15 components, found {len(components)}")
    for c in components:
        if not c.get("owner"):
            errors.append(f"Component {c.get('component_id')} has no owner")
        if c.get("owner") not in person_ids:
            errors.append(f"Component {c.get('component_id')} owner {c.get('owner')} is not a known person")

    # people with facts
    for p in people:
        if not p.get("facts") or len(p["facts"]) == 0:
            errors.append(f"Person {p.get('person_id')} has no useful facts")

    # connections between relevant components
    conn_pairs = {(c.get("from"), c.get("to")) for c in connections}
    if len(conn_pairs) < 3:
        errors.append(f"Expected at least 3 component connections, found {len(conn_pairs)}")
    for a, b in conn_pairs:
        if a not in comp_ids:
            errors.append(f"Connection source {a} is not a known component")
        if b not in comp_ids:
            errors.append(f"Connection target {b} is not a known component")

    # 3+ failure scenarios
    if len(failures) < 3:
        errors.append(f"Expected at least 3 failure scenarios, found {len(failures)}")
    for f in failures:
        for key in ("scenario_id", "name", "description", "expected_control"):
            if not f.get(key):
                errors.append(f"Failure scenario {f.get('scenario_id')} missing {key}")

    # boundary separation present
    for key in ("local_world_specification", "offline_simulation", "actual_sim_hours_world_creation_and_validation"):
        if key not in boundary:
            errors.append(f"Boundary missing {key}")
    if "BLOCKED" not in str(boundary.get("actual_sim_hours_world_creation_and_validation", "")):
        errors.append("Boundary does not clearly mark actual Sim Hours access as blocked")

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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())