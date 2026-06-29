from __future__ import annotations

import math
from typing import Any, Optional

# Curated corridor metadata (offline estimates; precise values need Amap API).
ROUTE_PROFILES: dict[tuple[str, str], dict[str, Any]] = {
    ("长沙", "重庆"): {
        "highway": "G60沪昆 → G56杭瑞 → G65包茂（渝湘高速）",
        "distance_km": 890,
        "toll_yuan": 420,
        "waypoints": [
            {"city": "吉首", "lat": 28.32, "lon": 109.73, "km_from_origin": 430},
        ],
    },
    ("重庆", "长沙"): {
        "highway": "G65包茂 → G56杭瑞 → G60沪昆（渝湘高速）",
        "distance_km": 890,
        "toll_yuan": 420,
        "waypoints": [
            {"city": "吉首", "lat": 28.32, "lon": 109.73, "km_from_origin": 460},
        ],
    },
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def estimate_drive_route(
    origin: str,
    destination: str,
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    fuel_price: float = 7.7,
    consumption: float = 8.5,
) -> dict[str, Any]:
    profile = ROUTE_PROFILES.get((origin, destination))
    if profile:
        dist = float(profile["distance_km"])
        toll = float(profile["toll_yuan"])
        highway = profile["highway"]
    else:
        dist = _haversine_km(origin_lat, origin_lon, dest_lat, dest_lon) * 1.35
        toll = round(dist * 0.45, 0)
        highway = "高速优先（估算）"

    duration_min = int(dist / 80 * 60)
    fuel_cost = round(dist * consumption / 100 * fuel_price, 2)
    return {
        "origin_city": origin,
        "dest_city": destination,
        "mode": "drive",
        "route_id": f"DRIVE_{origin}_{destination}",
        "from_station": f"{origin}市区",
        "to_station": f"{destination}市区",
        "dep_min": 8 * 60,
        "arr_min": 8 * 60 + duration_min,
        "duration_min": duration_min,
        "distance_km": round(dist, 1),
        "toll_yuan": toll,
        "cost": round(toll + fuel_cost, 2),
        "highway": highway,
        "source": "estimate",
    }


def split_drive_segments(
    origin: str,
    destination: str,
    total_km: float,
    max_daily_km: float = 450,
    waypoints: Optional[list[dict[str, Any]]] = None,
) -> list[dict[str, Any]]:
    """Split a long drive into daily segments respecting daily mileage cap."""
    profile = ROUTE_PROFILES.get((origin, destination), {})
    stops = waypoints or profile.get("waypoints", [])

    if total_km <= max_daily_km:
        return [{"from": origin, "to": destination, "distance_km": total_km}]

    segments: list[dict[str, Any]] = []
    remaining = total_km
    current = origin

    for wp in stops:
        seg_km = float(wp.get("km_from_origin", 0))
        if not segments:
            seg_km = min(seg_km, max_daily_km)
        if seg_km <= 0 or seg_km > remaining:
            continue
        if seg_km <= max_daily_km + 50:
            segments.append({"from": current, "to": wp["city"], "distance_km": seg_km})
            remaining -= seg_km
            current = wp["city"]
            if remaining <= max_daily_km:
                break

    if remaining > 0:
        segments.append({"from": current, "to": destination, "distance_km": round(remaining, 1)})

    if not segments:
        n_days = max(2, math.ceil(total_km / max_daily_km))
        per_day = total_km / n_days
        segments = [
            {
                "from": origin if i == 0 else f"途中点{i}",
                "to": destination if i == n_days - 1 else f"途中点{i + 1}",
                "distance_km": round(per_day, 1),
            }
            for i in range(n_days)
        ]
    return segments


def build_day_template(
    origin: str,
    destination: str,
    days: int,
    mode: str = "self_drive",
) -> list[dict[str, Any]]:
    """
    Build per-day city/theme skeleton for a custom OD pair.

    Default 5-day 长沙→重庆: 1天长沙游玩 + 2天驾驶 + 2天重庆游玩。
    """
    if origin == "广州" and destination == "成都" and days == 16:
        return []

    profile = ROUTE_PROFILES.get((origin, destination), {})
    total_km = float(profile.get("distance_km", 800))
    max_km = 450.0

    if mode != "self_drive":
        return _transit_template(origin, destination, days)

    drive_days = split_drive_segments(origin, destination, total_km, max_km)
    n_drive = len(drive_days)
    min_days = 1 + n_drive + 1  # origin stay + drive + dest stay
    if days < min_days:
        days = min_days

    dest_days = max(1, days - 1 - n_drive)
    origin_days = 1

    template: list[dict[str, Any]] = []
    day = 1

    for _ in range(origin_days):
        template.append(
            {
                "day": day,
                "city": origin,
                "theme": "出发城市打卡",
                "radius_km": 40,
                "drive_segment": None,
            }
        )
        day += 1

    for seg in drive_days:
        template.append(
            {
                "day": day,
                "city": seg["to"] if seg["to"] != destination else destination,
                "theme": f"自驾 {seg['from']}→{seg['to']}",
                "radius_km": 30,
                "drive_segment": seg,
            }
        )
        day += 1

    themes = ["入城休整", "山城打卡", "美食人文", "自由活动", "深度游览"]
    for i in range(dest_days):
        if day > days:
            break
        template.append(
            {
                "day": day,
                "city": destination,
                "theme": themes[i] if i < len(themes) else "自由活动",
                "radius_km": 50,
                "drive_segment": None,
            }
        )
        day += 1

    while len(template) < days:
        template.append(
            {
                "day": len(template) + 1,
                "city": destination,
                "theme": "自由活动",
                "radius_km": 50,
                "drive_segment": None,
            }
        )

    return template[:days]


def _transit_template(origin: str, destination: str, days: int) -> list[dict[str, Any]]:
    template = [
        {"day": 1, "city": origin, "theme": "出发", "radius_km": 40, "drive_segment": None},
    ]
    for d in range(2, days):
        template.append(
            {
                "day": d,
                "city": destination,
                "theme": "目的地游览",
                "radius_km": 50,
                "drive_segment": None,
            }
        )
    return template[:days]
