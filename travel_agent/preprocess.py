from __future__ import annotations

import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from travel_agent.models import CITY_SLUGS

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"
SANDBOX = DATA_DIR / "chinatravel-sandbox"
RULES_DIR = DATA_DIR / "rules"

CITY_DISPLAY = {"guangzhou": "广州", "chengdu": "成都", "chongqing": "重庆"}
CITY_PREFIX = {"guangzhou": "gz", "chengdu": "cd", "chongqing": "cq"}
FOCUS_CITIES = list(CITY_DISPLAY.keys())
DEEP_CITIES = set(CITY_DISPLAY.values())


def _normalize_city(raw: Any) -> str:
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return ""
    city = str(raw).strip()
    if not city or city.lower() == "nan":
        return ""
    for suffix in ("市", "地区", "盟"):
        if city.endswith(suffix):
            city = city[: -len(suffix)]
    if city.endswith("自治州"):
        city = city[: -3]
        for ethnic in (
            "藏族羌族",
            "土家族苗族",
            "苗族侗族",
            "布依族苗族",
            "哈尼族彝族",
            "壮族苗族",
            "傣族景颇族",
            "傈僳族",
            "蒙古族藏族自治州",
            "朝鲜族",
            "回族",
            "蒙古族",
            "壮族",
            "彝族",
            "傣族",
            "白族",
            "羌族",
        ):
            city = city.replace(ethnic, "")
        return city.rstrip("族") or city
    return city


def _city_slug(city: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "", city)
    return slug[:8] or "xx"


def _time_to_minutes(value: Any) -> Optional[int]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    text = str(value).strip()
    if not text or text == "-":
        return None
    if ":" in text:
        parts = text.split(":")
        try:
            h, m = int(parts[0]), int(parts[1])
            return h * 60 + m
        except (ValueError, IndexError):
            return None
    try:
        return int(float(text) * 60)
    except ValueError:
        return None


def _normalize_name(name: str) -> str:
    text = str(name).strip()
    for suffix in (
        "风景名胜区",
        "旅游景区",
        "风景区",
        "景区",
        "旅游区",
        "--",
        "·",
    ):
        text = text.replace(suffix, "")
    return re.sub(r"\s+", "", text)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _name_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize_name(a), _normalize_name(b)).ratio()


def _parse_city_from_station(name: str) -> str:
    for city in ("广州", "成都", "重庆", "北京", "上海", "深圳", "杭州", "南京", "武汉", "苏州"):
        if city in name:
            return city
    return name


def _load_vehicle_rules() -> list[dict[str, Any]]:
    path = RULES_DIR / "scenic_vehicle_access.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _match_vehicle_rule(name: str, rules: list[dict[str, Any]]) -> dict[str, Any]:
    best: dict[str, Any] = {}
    best_score = 0.0
    for rule in rules:
        score = _name_similarity(name, rule["name"])
        if score > best_score:
            best_score = score
            best = rule
    if best_score >= 0.55:
        return {
            "vehicle_access": best.get("vehicle_access", ""),
            "shuttle_required": bool(best.get("shuttle_required", False)),
            "parking_notes": best.get("notes", ""),
        }
    return {"vehicle_access": "", "shuttle_required": False, "parking_notes": ""}


def _load_chinatravel_pois(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    base = SANDBOX / "database"

    for slug, city in CITY_DISPLAY.items():
        for category, subdir, type_default in (
            ("attraction", "attractions", ""),
            ("restaurant", "restaurants", ""),
            ("hotel", "accommodations", ""),
        ):
            csv_path = base / subdir / slug / (
                "attractions.csv" if category == "attraction" else f"{subdir}_{slug}.csv"
                if subdir == "restaurants"
                else "accommodations.csv"
            )
            if not csv_path.exists():
                alt = list((base / subdir / slug).glob("*.csv"))
                csv_path = alt[0] if alt else csv_path
            if not csv_path.exists():
                continue

            df = pd.read_csv(csv_path)
            for _, r in df.iterrows():
                name = str(r.get("name", "")).strip()
                if not name:
                    continue
                open_min = _time_to_minutes(r.get("opentime"))
                close_min = _time_to_minutes(r.get("endtime"))
                rec_min = r.get("recommendmintime", 0) or 0
                rec_max = r.get("recommendmaxtime", 0) or 0
                duration_min = int(((float(rec_min) + float(rec_max)) / 2) * 60) if rec_max else 90
                duration_max_min = int(float(rec_max) * 60) if rec_max else duration_min

                vehicle = _match_vehicle_rule(name, rules) if category == "attraction" else {
                    "vehicle_access": "parking_nearby" if category == "hotel" else "",
                    "shuttle_required": False,
                    "parking_notes": "",
                }

                sub_type = str(r.get("type", r.get("cuisine", r.get("featurehoteltype", type_default))))
                prefix = CITY_PREFIX[slug]
                row_id = f"{prefix}_{category[0]}{int(r.get('id', len(rows)))}"

                rows.append(
                    {
                        "poi_id": row_id,
                        "name": name,
                        "name_aliases": json.dumps([], ensure_ascii=False),
                        "city": city,
                        "province": {"广州": "广东", "成都": "四川", "重庆": "重庆"}[city],
                        "category": category,
                        "sub_type": sub_type,
                        "level": "",
                        "lat": float(r["lat"]),
                        "lon": float(r["lon"]),
                        "coord_sys": "GCJ02",
                        "open_min": open_min,
                        "close_min": close_min,
                        "price": float(r.get("price", 0) or 0),
                        "duration_min": duration_min,
                        "duration_max_min": duration_max_min,
                        "source": "chinatravel",
                        "vehicle_access": vehicle["vehicle_access"],
                        "shuttle_required": int(vehicle["shuttle_required"]),
                        "parking_notes": vehicle["parking_notes"],
                        "in_sandbox": 1,
                        "coverage_tier": "deep",
                        "recommended_food": str(r.get("recommendedfood", "") or ""),
                        "num_bed": int(r.get("numbed", 0) or 0),
                    }
                )
    return rows


def _load_a_level_pois(
    existing: list[dict[str, Any]], rules: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    rows = list(existing)
    existing_keys = {
        (r["city"], _normalize_name(r["name"]), round(r["lat"], 3), round(r["lon"], 3))
        for r in rows
        if r["category"] == "attraction"
    }
    attractions_by_city: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        if r["category"] == "attraction":
            attractions_by_city.setdefault(r["city"], []).append(r)

    national_path = DATA_DIR / "scenic-spots" / "a-level-national.csv"
    if national_path.exists():
        sources = [("national", national_path)]
    else:
        sources = [
            ("province", DATA_DIR / "scenic-spots" / f"a-level-{p}.csv")
            for p in ("广东", "四川", "重庆")
        ]

    counter = 0
    for source_kind, path in sources:
        if not path.exists():
            continue
        df = pd.read_csv(path)
        for i, r in df.iterrows():
            name = str(r.get("景区名称", "")).strip()
            if not name:
                continue
            lat = r.get("坐标(GCJ02)Lat", r.get("坐标(WGS84)Lat"))
            lon = r.get("坐标(GCJ02)Lng", r.get("坐标(WGS84)Lng"))
            if pd.isna(lat) or pd.isna(lon):
                continue

            province = str(r.get("所属省份", "")).strip()
            city = _normalize_city(r.get("所属城市", ""))
            if not city:
                continue

            key = (city, _normalize_name(name), round(float(lat), 3), round(float(lon), 3))
            if key in existing_keys:
                continue

            dup = False
            for ex in attractions_by_city.get(city, []):
                if _name_similarity(ex["name"], name) >= 0.82:
                    dup = True
                    aliases = json.loads(ex.get("name_aliases") or "[]")
                    if name not in aliases and name != ex["name"]:
                        aliases.append(name)
                        ex["name_aliases"] = json.dumps(aliases, ensure_ascii=False)
                    level = str(r.get("等级", ""))
                    if level and not ex.get("level"):
                        ex["level"] = level
                    break
                if _haversine_km(ex["lat"], ex["lon"], float(lat), float(lon)) < 0.8:
                    dup = True
                    break
            if dup:
                continue

            vehicle = _match_vehicle_rule(name, rules)
            counter += 1
            poi_id = f"al_{_city_slug(city)}_{counter}"
            row = {
                "poi_id": poi_id,
                "name": name,
                "name_aliases": json.dumps([], ensure_ascii=False),
                "city": city,
                "province": province,
                "category": "attraction",
                "sub_type": "A级景区",
                "level": str(r.get("等级", "")),
                "lat": float(lat),
                "lon": float(lon),
                "coord_sys": "GCJ02",
                "open_min": 480,
                "close_min": 1080,
                "price": 0.0,
                "duration_min": 120,
                "duration_max_min": 240,
                "source": "a_level",
                "vehicle_access": vehicle["vehicle_access"],
                "shuttle_required": int(vehicle["shuttle_required"]),
                "parking_notes": vehicle["parking_notes"],
                "in_sandbox": 0,
                "coverage_tier": "shallow",
                "recommended_food": "",
                "num_bed": 0,
            }
            rows.append(row)
            existing_keys.add(key)
            attractions_by_city.setdefault(city, []).append(row)
    return rows


def _load_intercity_routes() -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    train_dir = SANDBOX / "database" / "intercity_transport" / "train"
    focus = set(CITY_DISPLAY.values())

    if train_dir.exists():
        for f in train_dir.glob("from_*_to_*.json"):
            m = re.match(r"from_(.+)_to_(.+)\.json", f.name)
            if not m:
                continue
            origin, dest = m.group(1), m.group(2)
            if origin not in focus and dest not in focus:
                continue
            for item in json.loads(f.read_text(encoding="utf-8")):
                dep_min = _time_to_minutes(item.get("BeginTime"))
                arr_min = _time_to_minutes(item.get("EndTime"))
                if dep_min is not None and arr_min is not None and arr_min < dep_min:
                    arr_min += 24 * 60
                routes.append(
                    {
                        "origin_city": origin,
                        "dest_city": dest,
                        "mode": "train",
                        "route_id": item.get("TrainID", ""),
                        "from_station": item.get("From", ""),
                        "to_station": item.get("To", ""),
                        "dep_min": dep_min,
                        "arr_min": arr_min,
                        "duration_min": int(float(item.get("Duration", 0)) * 60),
                        "cost": float(item.get("Cost", 0)),
                    }
                )

    plane_path = SANDBOX / "database" / "intercity_transport" / "airplane.jsonl"
    if plane_path.exists():
        with plane_path.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                item = json.loads(line)
                from_city = _parse_city_from_station(item.get("From", ""))
                to_city = _parse_city_from_station(item.get("To", ""))
                if from_city not in focus and to_city not in focus:
                    continue
                dep_min = _time_to_minutes(item.get("BeginTime"))
                arr_min = _time_to_minutes(item.get("EndTime"))
                if dep_min is not None and arr_min is not None and arr_min < dep_min:
                    arr_min += 24 * 60
                routes.append(
                    {
                        "origin_city": from_city,
                        "dest_city": to_city,
                        "mode": "airplane",
                        "route_id": item.get("FlightID", ""),
                        "from_station": item.get("From", ""),
                        "to_station": item.get("To", ""),
                        "dep_min": dep_min,
                        "arr_min": arr_min,
                        "duration_min": int(float(item.get("Duration", 0)) * 60),
                        "cost": float(item.get("Cost", 0)),
                    }
                )

    # self-drive estimates for key OD pairs
    defaults = json.loads((RULES_DIR / "drive_planning_defaults.json").read_text(encoding="utf-8"))
    corridor = defaults.get("route_corridor", {})
    cost_ref = defaults.get("cost_reference", {})
    od_pairs = [
        ("广州", "成都", corridor.get("approx_distance_km", 1650), cost_ref.get("toll_estimate_gz_to_cd_yuan", 850)),
        ("广州", "重庆", 1300, 680),
        ("重庆", "成都", 320, 180),
        ("成都", "广州", corridor.get("approx_distance_km", 1650), cost_ref.get("toll_estimate_gz_to_cd_yuan", 850)),
        ("长沙", "重庆", 890, 420),
        ("长沙", "吉首", 430, 200),
        ("吉首", "重庆", 460, 220),
    ]
    for origin, dest, dist, toll in od_pairs:
        routes.append(
            {
                "origin_city": origin,
                "dest_city": dest,
                "mode": "drive",
                "route_id": f"DRIVE_{origin}_{dest}",
                "from_station": f"{origin}市区",
                "to_station": f"{dest}市区",
                "dep_min": 8 * 60,
                "arr_min": 8 * 60 + int(dist / 80 * 60),
                "duration_min": int(dist / 80 * 60),
                "cost": float(toll) + round(dist * 8.5 / 100 * 7.7, 2),
                "distance_km": dist,
                "toll_yuan": toll,
            }
        )
    return routes


def _load_city_hubs() -> list[dict[str, Any]]:
    hubs: list[dict[str, Any]] = []
    poi_base = SANDBOX / "database" / "poi"
    keywords = ("机场", "火车站", "南站", "北站", "东站", "西站", "站")

    for slug, city in CITY_DISPLAY.items():
        poi_file = poi_base / slug / "poi.json"
        if not poi_file.exists():
            continue
        items = json.loads(poi_file.read_text(encoding="utf-8"))
        for item in items:
            name = item.get("name", "")
            if not any(k in name for k in keywords):
                continue
            if "地铁" in name or "公交" in name:
                continue
            pos = item.get("position", [0, 0])
            hub_type = "airport" if "机场" in name else "rail"
            hubs.append(
                {
                    "city": city,
                    "name": name,
                    "hub_type": hub_type,
                    "lat": float(pos[0]),
                    "lon": float(pos[1]),
                    "province": {"广州": "广东", "成都": "四川", "重庆": "重庆"}[city],
                    "attraction_count": 0,
                }
            )

    centers_path = DATA_DIR / "reference" / "city_centers.csv"
    if centers_path.exists():
        centers = pd.read_csv(centers_path)
        hub_cities = {h["city"] for h in hubs if h["hub_type"] == "city_center"}
        for _, row in centers.iterrows():
            city = str(row["city"])
            if city in hub_cities:
                continue
            hubs.append(
                {
                    "city": city,
                    "name": f"{city}市中心",
                    "hub_type": "city_center",
                    "lat": float(row["lat"]),
                    "lon": float(row["lon"]),
                    "province": str(row.get("province", "")),
                    "attraction_count": int(row.get("attraction_count", 0) or 0),
                }
            )
    return hubs


def _build_daily_pools(pois: pd.DataFrame, days: int = 16) -> list[dict[str, Any]]:
    """16-day Guangzhou->Chengdu self-drive skeleton with per-day POI candidates."""
    template = [
        (1, "广州", "出发准备", 30),
        (2, "广州", "粤北出发", 80),
        (3, "重庆", "入渝休整", 50),
        (4, "重庆", "山城打卡", 40),
        (5, "成都", "抵达成都", 30),
        (6, "成都", "熊猫与市区", 25),
        (7, "成都", "人文古迹", 25),
        (8, "成都", "博物馆与休闲", 25),
        (9, "成都", "都江堰青城山", 60),
        (10, "成都", "乐山一日游", 80),
        (11, "成都", "峨眉山", 80),
        (12, "成都", "休整美食", 20),
        (13, "成都", "三星堆或周边", 70),
        (14, "成都", "川西可选", 100),
        (15, "成都", "自由活动", 20),
        (16, "成都", "返程准备", 30),
    ]

    pools: list[dict[str, Any]] = []
    for day, city, theme, radius_km in template[:days]:
        city_pois = pois[pois["city"] == city]
        center = city_pois[city_pois["category"] == "attraction"]
        if center.empty:
            center_lat, center_lon = 30.57, 104.06
        else:
            center_lat, center_lon = center["lat"].mean(), center["lon"].mean()

        def pick(category: str, n: int, level_first: bool = False) -> list[str]:
            sub = city_pois[city_pois["category"] == category].copy()
            if sub.empty:
                return []
            if category == "attraction":
                sub["dist"] = sub.apply(
                    lambda r: _haversine_km(center_lat, center_lon, r["lat"], r["lon"]),
                    axis=1,
                )
                sub = sub[sub["dist"] <= radius_km]
                if level_first and "level" in sub.columns:
                    sub["level_rank"] = sub["level"].map({"5A": 0, "4A": 1, "3A": 2}).fillna(9)
                    sub = sub.sort_values(["level_rank", "price", "dist"])
                else:
                    sub = sub.sort_values(["price", "dist"])
            else:
                sub = sub.sort_values("price")
            return sub["poi_id"].head(n).tolist()

        pools.append(
            {
                "day": day,
                "city": city,
                "theme": theme,
                "radius_km": radius_km,
                "candidates": {
                    "attractions": pick("attraction", 12, level_first=True),
                    "restaurants": pick("restaurant", 8),
                    "hotels": pick("hotel", 6),
                },
            }
        )
    return pools


def _minutes_to_hhmm(minutes: Optional[int]) -> str:
    if minutes is None:
        return ""
    minutes = minutes % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def build_processed_data(
    processed_dir: Path | None = None,
    days: int = 16,
) -> Path:
    processed_dir = processed_dir or PROCESSED_DIR
    processed_dir.mkdir(parents=True, exist_ok=True)
    pools_dir = processed_dir / "daily_pools"
    pools_dir.mkdir(exist_ok=True)

    rules = _load_vehicle_rules()
    pois = _load_a_level_pois(_load_chinatravel_pois(rules), rules)
    poi_df = pd.DataFrame(pois)
    routes = _load_intercity_routes()
    routes_df = pd.DataFrame(routes)
    hubs = _load_city_hubs()
    hubs_df = pd.DataFrame(hubs)
    daily_pools = _build_daily_pools(poi_df, days=days)

    db_path = processed_dir / "travel.db"
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    poi_df.to_sql("poi_master", conn, index=False)
    routes_df.to_sql("intercity_routes", conn, index=False)
    hubs_df.to_sql("city_hubs", conn, index=False)

    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_poi_city_cat ON poi_master(city, category);
        CREATE INDEX IF NOT EXISTS idx_poi_province ON poi_master(province);
        CREATE INDEX IF NOT EXISTS idx_poi_tier ON poi_master(coverage_tier);
        CREATE INDEX IF NOT EXISTS idx_poi_level ON poi_master(level);
        CREATE INDEX IF NOT EXISTS idx_ic_od ON intercity_routes(origin_city, dest_city, mode);
        CREATE INDEX IF NOT EXISTS idx_hub_city ON city_hubs(city, hub_type);
        """
    )

    defaults = json.loads((RULES_DIR / "drive_planning_defaults.json").read_text(encoding="utf-8"))
    conn.execute(
        "CREATE TABLE drive_rules (key TEXT PRIMARY KEY, value TEXT)"
    )
    conn.execute(
        "INSERT INTO drive_rules VALUES (?, ?)",
        ("defaults", json.dumps(defaults, ensure_ascii=False)),
    )
    conn.commit()
    conn.close()

    poi_df.to_parquet(processed_dir / "poi_master.parquet", index=False)

    intercity_index: dict[str, Any] = {}
    for (origin, dest), group in routes_df.groupby(["origin_city", "dest_city"]):
        key = f"{origin}->{dest}"
        intercity_index[key] = {}
        for mode, sub in group.groupby("mode"):
            records = sub.sort_values(["cost", "duration_min"]).head(10)
            intercity_index[key][mode] = records.assign(
                dep_time=records["dep_min"].map(_minutes_to_hhmm),
                arr_time=records["arr_min"].map(_minutes_to_hhmm),
            ).to_dict(orient="records")

    (processed_dir / "intercity_index.json").write_text(
        json.dumps(intercity_index, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    hubs_by_city: dict[str, list[dict[str, Any]]] = {}
    for city, group in hubs_df.groupby("city"):
        hubs_by_city[city] = group.to_dict(orient="records")
    (processed_dir / "city_hubs.json").write_text(
        json.dumps(hubs_by_city, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    for pool in daily_pools:
        day_file = pools_dir / f"day_{pool['day']:02d}.json"
        day_file.write_text(json.dumps(pool, ensure_ascii=False, indent=2), encoding="utf-8")

    # RAG chunks
    chunks_path = processed_dir / "poi_chunks.jsonl"
    with chunks_path.open("w", encoding="utf-8") as f:
        for _, row in poi_df[poi_df["category"] == "attraction"].iterrows():
            chunk = {
                "poi_id": row["poi_id"],
                "city": row["city"],
                "text": (
                    f"{row['name']}（{row.get('level') or '景点'}·{row['city']}）\n"
                    f"类型：{row['sub_type']}\n"
                    f"门票约{row['price']}元，建议游玩{row['duration_min']}-{row['duration_max_min']}分钟\n"
                    f"自驾：{row['vehicle_access'] or '未知'}，换乘：{'是' if row['shuttle_required'] else '否'}\n"
                    f"{row['parking_notes']}"
                ).strip(),
            }
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "coverage_tier": "A",
        "poi_count": len(poi_df),
        "deep_poi_count": int((poi_df["coverage_tier"] == "deep").sum()),
        "shallow_attraction_count": int(
            ((poi_df["coverage_tier"] == "shallow") & (poi_df["category"] == "attraction")).sum()
        ),
        "route_count": len(routes_df),
        "hub_count": len(hubs_df),
        "city_count": int(poi_df["city"].nunique()),
        "province_count": int(poi_df["province"].nunique()),
        "deep_cities": sorted(DEEP_CITIES),
        "daily_pool_days": len(daily_pools),
        "cities": sorted(poi_df["city"].unique().tolist()),
        "db_path": str(db_path.relative_to(ROOT)),
    }
    (processed_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return db_path
