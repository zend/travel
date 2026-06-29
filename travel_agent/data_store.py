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
        province: Optional[str] = None,
        coverage_tier: Optional[str] = None,
        poi_ids: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM poi_master WHERE city=? AND category=?"
        params: list[Any] = [city, category]
        if province:
            sql += " AND province=?"
            params.append(province)
        if coverage_tier:
            sql += " AND coverage_tier=?"
            params.append(coverage_tier)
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

    def search_attractions(
        self,
        province: Optional[str] = None,
        city: Optional[str] = None,
        level: Optional[str] = None,
        keyword: Optional[str] = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM poi_master WHERE category='attraction'"
        params: list[Any] = []
        if province:
            sql += " AND province=?"
            params.append(province)
        if city:
            sql += " AND city=?"
            params.append(city)
        if level:
            sql += " AND level=?"
            params.append(level)
        if keyword:
            sql += " AND (name LIKE ? OR name_aliases LIKE ?)"
            kw = f"%{keyword}%"
            params.extend([kw, kw])
        sql += (
            " ORDER BY CASE level WHEN '5A' THEN 0 WHEN '4A' THEN 1 WHEN '3A' THEN 2 ELSE 9 END, "
            "CASE coverage_tier WHEN 'deep' THEN 0 ELSE 1 END LIMIT ?"
        )
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def list_cities(
        self,
        province: Optional[str] = None,
        deep_only: bool = False,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT city, province,
                   SUM(CASE WHEN category='attraction' THEN 1 ELSE 0 END) AS attraction_count,
                   SUM(CASE WHEN coverage_tier='deep' THEN 1 ELSE 0 END) AS deep_poi_count,
                   MAX(coverage_tier) AS best_coverage
            FROM poi_master
            WHERE 1=1
        """
        params: list[Any] = []
        if province:
            sql += " AND province=?"
            params.append(province)
        if deep_only:
            sql += " AND coverage_tier='deep'"
        sql += """
            GROUP BY city, province
            ORDER BY attraction_count DESC, city
            LIMIT ?
        """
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

    def _hub_center(self, city: str) -> tuple[float, float] | None:
        hubs = self.get_city_hubs(city)
        if not hubs:
            return None
        for h in hubs:
            if h.get("hub_type") == "city_center":
                return float(h["lat"]), float(h["lon"])
        return float(hubs[0]["lat"]), float(hubs[0]["lon"])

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
        if rows:
            return [dict(r) for r in rows]

        if mode == "drive":
            from travel_agent.route_builder import estimate_drive_route

            o = self._hub_center(origin)
            d = self._hub_center(dest)
            if o and d:
                cost_ref = self.drive_defaults.get("cost_reference", {})
                fuel = cost_ref.get("default_fuel_consumption_l_per_100km", 8.5)
                price = cost_ref.get("fuel_prices_yuan_per_liter_2025", {}).get(
                    "chongqing_92", 7.7
                )
                return [
                    estimate_drive_route(
                        origin, dest, o[0], o[1], d[0], d[1], price, fuel
                    )
                ]
        return []

    def build_pool_for_city(
        self,
        city: str,
        theme: str = "",
        radius_km: float = 40,
        attraction_limit: int = 12,
    ) -> dict[str, Any]:
        """Build a candidate pool dynamically for cities without precomputed daily_pools."""
        attractions = self.search_attractions(city=city, limit=attraction_limit)
        restaurants = self.search_poi(city, "restaurant", limit=8)
        hotels = self.search_poi(city, "hotel", limit=6)
        return {
            "city": city,
            "theme": theme,
            "radius_km": radius_km,
            "candidates": {
                "attractions": [a["poi_id"] for a in attractions],
                "restaurants": [r["poi_id"] for r in restaurants],
                "hotels": [h["poi_id"] for h in hotels],
            },
        }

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

    def search_chunks(
        self,
        city: Optional[str] = None,
        keyword: str = "",
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        path = self.processed_dir / "poi_chunks.jsonl"
        if not path.exists():
            return []
        hits = []
        kw = keyword.lower()
        with path.open(encoding="utf-8") as f:
            for line in f:
                item = json.loads(line)
                if city and item.get("city") != city:
                    continue
                text = item.get("text", "").lower()
                if kw and kw not in text and kw not in item.get("poi_id", ""):
                    continue
                hits.append(item)
                if len(hits) >= limit:
                    break
        return hits
