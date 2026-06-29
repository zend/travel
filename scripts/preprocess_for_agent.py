#!/usr/bin/env python3
"""Build processed SQLite/JSON assets for the travel agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from travel_agent.preprocess import PROCESSED_DIR, build_processed_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Preprocess travel MVP data for agent")
    parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_DIR,
        help="Output directory (default: data/processed)",
    )
    parser.add_argument("--days", type=int, default=16, help="Daily pool template days")
    args = parser.parse_args()

    db_path = build_processed_data(args.output, days=args.days)
    manifest = args.output / "manifest.json"
    print(f"Processed data written to {args.output}")
    print(f"SQLite: {db_path}")
    print(f"Manifest: {manifest}")
    if manifest.exists():
        print(manifest.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
