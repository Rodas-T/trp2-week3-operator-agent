"""CLI entry point for the operator.

Examples (PowerShell):
    $env:PYTHONPATH="src"; python -m sales_operator.cli init
    $env:PYTHONPATH="src"; python -m sales_operator.cli smoke
    $env:PYTHONPATH="src"; python -m sales_operator.cli eval --seed 7
"""

from __future__ import annotations

import argparse
import json
import sys

from sales_operator.config import ConfigurationError, load_settings
from sales_operator.database import init_database, prepare_database
from sales_operator.products.catalog import seed_products
from sales_operator.utils.logging import configure_logging, get_logger

log = get_logger("sales_operator.cli")


def _build_operator(settings):
    from sales_operator.operator import Operator

    db = init_database(settings)
    seed_products(db)
    return Operator(settings, db=db)


def cmd_init(_args: argparse.Namespace) -> int:
    settings = load_settings()
    report = prepare_database(settings)
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["ok"] else 1


def cmd_smoke(_args: argparse.Namespace) -> int:
    from sales_operator.smoke import run_smoke

    settings = load_settings()
    return 0 if run_smoke(settings) else 1


def cmd_eval(args: argparse.Namespace) -> int:
    from sales_operator.evals.sales_cycle import run_evaluation

    report = run_evaluation(seed=args.seed, out_dir=load_settings().eval_dir)
    print(json.dumps(report["summary"], indent=2, default=str))
    return 0


def cmd_kill_switch(args: argparse.Namespace) -> int:
    settings = load_settings()
    operator = _build_operator(settings)
    if args.action == "activate":
        operator.kill_switch.activate(actor=args.actor, reason=args.reason)
        print("Kill switch ACTIVE")
    elif args.action == "deactivate":
        operator.kill_switch.deactivate(actor=args.actor, reason=args.reason)
        print("Kill switch cleared")
    else:
        print(json.dumps(operator.kill_switch.get_state().__dict__, indent=2, default=str))
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    settings = load_settings()
    operator = _build_operator(settings)
    counts = {
        "prospects": len(operator.db.query("SELECT * FROM prospects")),
        "approvals_pending": len(
            operator.db.query("SELECT * FROM approvals WHERE status = 'pending'")
        ),
        "tasks_open": len(
            operator.db.query("SELECT * FROM tasks WHERE status IN ('open','waiting_approval')")
        ),
        "audit_events": len(operator.db.query("SELECT * FROM audit_events")),
    }
    print(json.dumps(
        {"kill_switch": operator.kill_switch.get_state().__dict__, "counts": counts},
        indent=2, default=str,
    ))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sales_operator", description="TRP2 Week 3 Operator Agent")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize/migrate the database")
    sub.add_parser("smoke", help="Run the offline smoke test")
    sub.add_parser("status", help="Show operator status and counts")

    p_eval = sub.add_parser("eval", help="Run the offline sales-cycle evaluation")
    p_eval.add_argument("--seed", type=int, default=7)

    p_kill = sub.add_parser("kill-switch", help="Activate/deactivate/show the kill switch")
    p_kill.add_argument("action", choices=["activate", "deactivate", "show"])
    p_kill.add_argument("--actor", default="unknown")
    p_kill.add_argument("--reason", default="")

    return parser


def main(argv: list[str] | None = None) -> int:
    configure_logging("INFO")
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init":
            return cmd_init(args)
        if args.command == "smoke":
            return cmd_smoke(args)
        if args.command == "eval":
            return cmd_eval(args)
        if args.command == "kill-switch":
            return cmd_kill_switch(args)
        if args.command == "status":
            return cmd_status(args)
        build_parser().print_help()
        return 2
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())