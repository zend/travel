#!/usr/bin/env python3
"""Run the travel planner agent."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from travel_agent.agent import TravelPlannerAgent
from travel_agent.preprocess import PROCESSED_DIR, build_processed_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Travel planner agent")
    parser.add_argument("--origin", default="广州")
    parser.add_argument("--destination", default="成都")
    parser.add_argument("--days", type=int, default=16)
    parser.add_argument("--people", type=int, default=2)
    parser.add_argument("--mode", choices=["self_drive", "public_transit"], default="self_drive")
    parser.add_argument("--budget", type=float, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--preprocess",
        action="store_true",
        help="Run preprocessing before planning",
    )
    parser.add_argument("--explain-day", type=int, default=None, help="Dump tool trace for one day")
    args = parser.parse_args()

    if args.output is None:
        args.output = ROOT / "output" / f"plan_{args.origin}_{args.destination}_{args.days}d.json"

    if args.preprocess or not (PROCESSED_DIR / "travel.db").exists():
        print("Running preprocessing...")
        build_processed_data(PROCESSED_DIR, days=args.days)

    agent = TravelPlannerAgent()

    if args.explain_day:
        detail = agent.explain_day(args.explain_day)
        print(json.dumps(detail, ensure_ascii=False, indent=2))
        return

    result = agent.plan_trip(
        origin=args.origin,
        destination=args.destination,
        days=args.days,
        people=args.people,
        mode=args.mode,
        budget=args.budget,
    )

    agent.export_plan(result, args.output)

    print(json.dumps({
        "output": str(args.output),
        "validation": result["validation"],
        "tool_calls": result["tool_calls"],
        "days_planned": len(result["plan"]["days"]),
        "total_cost": result["plan"]["total_cost"],
        "warnings": result["plan"].get("warnings", []),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
