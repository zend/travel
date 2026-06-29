from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


CITY_SLUGS = {
    "广州": "guangzhou",
    "成都": "chengdu",
    "重庆": "chongqing",
    "guangzhou": "广州",
    "chengdu": "成都",
    "chongqing": "重庆",
}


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
