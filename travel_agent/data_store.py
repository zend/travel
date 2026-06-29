from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = ROOT / "data" / "processed"


class TravelDataStore:
    """SQLite-backed store for agent tools."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (PROCESSED_DIR / "travel.db")
        if not self.db_path.exists():
            raise FileNotFoundError(
                f"Processed database not found: {self.db_path}. Run scripts/preprocess_for_agent.py first."
            )
        self.processed_dir = self.db_path.parent
        self._intercity_index: Optional[dict[str, Any]] = None
        self._drive_defaults: Optional[dict[str, Any]] = None

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    @property
    def intercity_index(self) -> dict[str, Any]:
        if self._intercity_index is None:
            path = self.processed_dir / "intercity_index.json"
            self._intercity_index = json.loads(path.read_text(encoding="utf-8"))
        return self._intercity_index

    @property
    def drive_defaults(self) -> dict[str, Any]:
        if self._drive_defaults is None:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT value FROM drive_rules WHERE key='defaults'"
                ).fetchone()
            self._drive_defaults = json.loads(row["value"]) if row else {}
        return self._drive_defaults

    def manifest(self) -> dict[str, Any]:
        path = self.processed_dir / "manifest.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def search_poi(
        self,
        city: str,
        category: str = "attraction",
        limit: int = 20,
        max_price: Optional[float] = None,
        level: Optional[str] = None,
        poi_ids: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM poi_master WHERE city=? AND category=?"
        params: list[Any] = [city, category]
        if max_price is not None:
            sql += " AND price <= ?"
            params.append(max_price)
        if level:
            sql += " AND level = ?"
            params.append(level)
        if poi_ids:
            placeholders = ",".join("?" * len(poi_ids))
            sql += f" AND poi_id IN ({placeholders})"
            params.extend(poi_ids)
        sql += " ORDER BY CASE level WHEN '5A' THEN 0 WHEN '4A' THEN 1 WHEN '3A' THEN 2 ELSE 9 END, price LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_poi(self, poi_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM poi_master WHERE poi_id=?", (poi_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_intercity(
        self,
        origin: str,
        dest: str,
        mode: str = "drive",
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        key = f"{origin}->{dest}"
        bucket = self.intercity_index.get(key, {}).get(mode, [])
        if bucket:
            return bucket[:limit]
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM intercity_routes
                WHERE origin_city=? AND dest_city=? AND mode=?
                ORDER BY cost, duration_min LIMIT ?
                """,
                (origin, dest, mode, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_city_hubs(self, city: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM city_hubs WHERE city=? ORDER BY hub_type, name",
                (city,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_daily_pool(self, day: int) -> dict[str, Any]:
        path = self.processed_dir / "daily_pools" / f"day_{day:02d}.json"
        if not path.exists():
            raise FileNotFoundError(f"No daily pool for day {day}")
        return json.loads(path.read_text(encoding="utf-8"))

    def resolve_candidates(self, pool: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        resolved: dict[str, list[dict[str, Any]]] = {}
        for cat, ids in pool.get("candidates", {}).items():
            items = []
            for poi_id in ids:
                poi = self.get_poi(poi_id)
                if poi:
                    items.append(poi)
            resolved[cat] = items
        return resolved

    def search_chunks(self, city: str, keyword: str, limit: int = 5) -> list[dict[str, Any]]:
        path = self.processed_dir / "poi_chunks.jsonl"
        if not path.exists():
            return []
        hits = []
        kw = keyword.lower()
        with path.open(encoding="utf-8") as f:
            for line in f:
                item = json.loads(line)
                if item.get("city") != city:
                    continue
                if kw in item.get("text", "").lower() or kw in item.get("poi_id", ""):
                    hits.append(item)
                if len(hits) >= limit:
                    break
        return hits
