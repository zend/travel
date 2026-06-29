from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


CHINATRAVEL_CITIES: dict[str, dict[str, str]] = {
    "beijing": {"display": "北京", "prefix": "bj", "province": "北京"},
    "shanghai": {"display": "上海", "prefix": "sh", "province": "上海"},
    "guangzhou": {"display": "广州", "prefix": "gz", "province": "广东"},
    "shenzhen": {"display": "深圳", "prefix": "sz", "province": "广东"},
    "hangzhou": {"display": "杭州", "prefix": "hz", "province": "浙江"},
    "nanjing": {"display": "南京", "prefix": "nj", "province": "江苏"},
    "suzhou": {"display": "苏州", "prefix": "su", "province": "江苏"},
    "wuhan": {"display": "武汉", "prefix": "wh", "province": "湖北"},
    "chengdu": {"display": "成都", "prefix": "cd", "province": "四川"},
    "chongqing": {"display": "重庆", "prefix": "cq", "province": "重庆"},
}

CHINATRAVEL_CITY_NAMES = [info["display"] for info in CHINATRAVEL_CITIES.values()]
DEEP_CITIES = set(CHINATRAVEL_CITY_NAMES)

CITY_SLUGS: dict[str, str] = {}
for slug, info in CHINATRAVEL_CITIES.items():
    CITY_SLUGS[info["display"]] = slug
    CITY_SLUGS[slug] = info["display"]


@dataclass
class TripRequest:
    origin: str = "广州"
    destination: str = "成都"
    days: int = 16
    people: int = 2
    mode: str = "self_drive"  # self_drive | public_transit
    budget: Optional[float] = None
    preferences: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Activity:
    type: str
    name: str
    start_time: str = ""
    end_time: str = ""
    cost: float = 0.0
    poi_id: str = ""
    notes: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DayPlan:
    day: int
    city: str
    theme: str = ""
    activities: list[Activity] = field(default_factory=list)
    drive_km: float = 0.0
    drive_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "day": self.day,
            "city": self.city,
            "theme": self.theme,
            "drive_km": self.drive_km,
            "drive_notes": self.drive_notes,
            "activities": [a.to_dict() for a in self.activities],
        }


@dataclass
class TravelPlan:
    request: TripRequest
    days: list[DayPlan] = field(default_factory=list)
    total_cost: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "request": self.request.to_dict(),
            "days": [d.to_dict() for d in self.days],
            "total_cost": round(self.total_cost, 2),
            "warnings": self.warnings,
        }
