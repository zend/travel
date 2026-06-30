from __future__ import annotations

from typing import Any, Optional

from travel_agent.models import Activity, DayPlan, TravelPlan, TripRequest
from travel_agent.tools import AgentTools


class RuleBasedPlanner:
    """Offline planner using preprocessed pools and tool layer."""

    def __init__(self, tools: AgentTools):
        self.tools = tools

    def _pick(
        self,
        items: list[dict[str, Any]],
        used: set[str],
        offset: int = 0,
    ) -> Optional[dict[str, Any]]:
        for item in items[offset:]:
            if item["poi_id"] not in used:
                return item
        return items[0] if items else None

    def _minutes_to_time(self, minutes: int) -> str:
        minutes = minutes % (24 * 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    def plan(self, request: TripRequest) -> TravelPlan:
        plan = TravelPlan(request=request)
        used_attractions: set[str] = set()
        used_restaurants: set[str] = set()
        warnings: list[str] = []

        for day in range(1, request.days + 1):
            pool_data = self.tools.get_daily_candidate_pool(day)
            pool = pool_data["pool"]
            resolved = pool_data["resolved"]
            city = pool["city"]
            theme = pool["theme"]
            day_plan = DayPlan(day=day, city=city, theme=theme)
            cursor = 8 * 60  # 08:00

            # Long-distance drive segments on transition days
            if day == 2 and request.mode == "self_drive":
                routes = self.tools.get_intercity_routes(
                    request.origin, "重庆", mode="drive", limit=1
                )["routes"]
                if routes:
                    r = routes[0]
                    day_plan.drive_km = float(r.get("distance_km", 1300))
                    day_plan.drive_notes = f"广州→重庆 长途段，约 {r.get('duration_min', 0) // 60} 小时"
                    day_plan.activities.append(
                        Activity(
                            type="drive",
                            name=f"自驾 {request.origin}→重庆",
                            start_time="08:00",
                            end_time=self._minutes_to_time(8 * 60 + int(r.get("duration_min", 600))),
                            cost=float(r.get("cost", 0)),
                            notes=day_plan.drive_notes,
                            meta=r,
                        )
                    )
                    cursor = 8 * 60 + int(r.get("duration_min", 600)) + 60
            elif day == 5 and request.mode == "self_drive":
                routes = self.tools.get_intercity_routes("重庆", request.destination, mode="drive", limit=1)[
                    "routes"
                ]
                if routes:
                    r = routes[0]
                    day_plan.drive_km = float(r.get("distance_km", 320))
                    day_plan.drive_notes = "重庆→成都"
                    day_plan.activities.append(
                        Activity(
                            type="drive",
                            name="自驾 重庆→成都",
                            start_time="09:00",
                            end_time=self._minutes_to_time(9 * 60 + int(r.get("duration_min", 240))),
                            cost=float(r.get("cost", 0)),
                            meta=r,
                        )
                    )
                    cursor = 10 * 60
            elif day == request.days and request.mode == "self_drive":
                routes = self.tools.get_intercity_routes(
                    request.destination, request.origin, mode="drive", limit=1
                )["routes"]
                if routes:
                    r = routes[0]
                    day_plan.drive_km = float(r.get("distance_km", 0))
                    day_plan.drive_notes = (
                        f"{request.destination}→{request.origin} 返程（可拆分为多天）"
                    )
                    max_plain = (
                        self.tools.get_drive_constraints()
                        .get("constraints", {})
                        .get("max_daily_drive_km_plain", 450)
                    )
                    if day_plan.drive_km > max_plain:
                        warnings.append(
                            f"第{request.days}天单日返程 {day_plan.drive_km:.0f}km "
                            f"超过单日自驾上限 {max_plain:.0f}km，不现实，"
                            f"建议改为航班/高铁或增加缓冲日"
                        )
                    day_plan.activities.append(
                        Activity(
                            type="drive",
                            name=f"返程 {request.destination}→{request.origin}",
                            start_time="07:00",
                            end_time="次日到达",
                            cost=float(r.get("cost", 0)),
                            notes=day_plan.drive_notes,
                            meta=r,
                        )
                    )

            # Attractions (1-2 per day)
            attractions = resolved.get("attractions", [])
            n_attr = 2 if theme not in ("休整美食", "自由活动", "返程准备") else 1
            for i in range(n_attr):
                poi = self._pick(attractions, used_attractions, i)
                if not poi:
                    break
                used_attractions.add(poi["poi_id"])
                duration = int(poi.get("duration_min") or 90)
                start = self._minutes_to_time(cursor)
                end = self._minutes_to_time(cursor + duration)
                day_plan.activities.append(
                    Activity(
                        type="attraction",
                        name=poi["name"],
                        start_time=start,
                        end_time=end,
                        cost=float(poi.get("price") or 0) * request.people,
                        poi_id=poi["poi_id"],
                        notes=poi.get("parking_notes") or "",
                        meta={
                            "level": poi.get("level"),
                            "shuttle_required": bool(poi.get("shuttle_required")),
                        },
                    )
                )
                cursor += duration + 30

            # Lunch
            restaurants = resolved.get("restaurants", [])
            lunch = self._pick(restaurants, used_restaurants, day % max(len(restaurants), 1))
            if lunch:
                used_restaurants.add(lunch["poi_id"])
                day_plan.activities.append(
                    Activity(
                        type="lunch",
                        name=lunch["name"],
                        start_time=self._minutes_to_time(cursor),
                        end_time=self._minutes_to_time(cursor + 60),
                        cost=float(lunch.get("price") or 80) * request.people,
                        poi_id=lunch["poi_id"],
                    )
                )
                cursor += 90

            # Hotel (except last day)
            if day < request.days:
                hotels = resolved.get("hotels", [])
                hotel = self._pick(hotels, set(), day % max(len(hotels), 1))
                if hotel:
                    rooms = max(1, (request.people + 1) // 2)
                    day_plan.activities.append(
                        Activity(
                            type="accommodation",
                            name=hotel["name"],
                            start_time="20:00",
                            end_time="08:00",
                            cost=float(hotel.get("price") or 350) * rooms,
                            poi_id=hotel["poi_id"],
                            meta={"num_bed": hotel.get("num_bed")},
                        )
                    )

            plan.days.append(day_plan)

        plan.total_cost = sum(a.cost for d in plan.days for a in d.activities)
        plan.warnings = warnings
        return plan
