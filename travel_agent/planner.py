from __future__ import annotations

from typing import Any, Optional

from travel_agent.models import Activity, DayPlan, TravelPlan, TripRequest
from travel_agent.route_builder import build_day_template
from travel_agent.tools import AgentTools

DEEP_CITIES = {"广州", "成都", "重庆"}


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

    def _is_default_gz_cd(self, request: TripRequest) -> bool:
        return (
            request.origin == "广州"
            and request.destination == "成都"
            and request.days == 16
        )

    def _resolve_day_pool(self, day: int, request: TripRequest) -> dict[str, Any]:
        if self._is_default_gz_cd(request):
            return self.tools.get_daily_candidate_pool(day)

        template = build_day_template(
            request.origin, request.destination, request.days, request.mode
        )
        if day < 1 or day > len(template):
            raise ValueError(f"No template for day {day}")
        spec = template[day - 1]
        pool = self.tools.store.build_pool_for_city(
            spec["city"], spec["theme"], spec["radius_km"]
        )
        pool["day"] = day
        pool["drive_segment"] = spec.get("drive_segment")
        resolved = self.tools.store.resolve_candidates(pool)
        return {"pool": pool, "resolved": resolved}

    def _add_drive_activity(
        self,
        day_plan: DayPlan,
        seg_from: str,
        seg_to: str,
        request: TripRequest,
        cursor: int,
    ) -> int:
        routes = self.tools.get_intercity_routes(seg_from, seg_to, mode="drive", limit=1)[
            "routes"
        ]
        if not routes and seg_from != request.origin:
            routes = self.tools.get_intercity_routes(
                request.origin, request.destination, mode="drive", limit=1
            )["routes"]
        if not routes:
            return cursor

        r = routes[0]
        dist = float(r.get("distance_km", 0))
        dur = int(r.get("duration_min", 600))
        highway = r.get("highway", "")
        day_plan.drive_km = dist
        day_plan.drive_notes = f"{seg_from}→{seg_to}，约 {dur // 60}h，{highway}".strip("，")
        day_plan.activities.append(
            Activity(
                type="drive",
                name=f"自驾 {seg_from}→{seg_to}",
                start_time=self._minutes_to_time(cursor),
                end_time=self._minutes_to_time(cursor + dur),
                cost=float(r.get("cost", 0)),
                notes=day_plan.drive_notes,
                meta=r,
            )
        )
        return cursor + dur + 60

    def plan(self, request: TripRequest) -> TravelPlan:
        if self._is_default_gz_cd(request):
            return self._plan_gz_cd(request)
        return self._plan_custom(request)

    def _plan_custom(self, request: TripRequest) -> TravelPlan:
        plan = TravelPlan(request=request)
        used_attractions: set[str] = set()
        used_restaurants: set[str] = set()
        warnings: list[str] = []

        if request.origin not in DEEP_CITIES:
            warnings.append(
                f"{request.origin} 为浅覆盖城市：有 A 级景区数据，暂无当地餐厅/酒店库"
            )

        full_route = self.tools.get_intercity_routes(
            request.origin, request.destination, mode="drive", limit=1
        )
        if full_route.get("routes"):
            r = full_route["routes"][0]
            warnings.append(
                f"全程约 {r.get('distance_km')}km / {r.get('duration_min', 0) // 60}h，"
                f"过路费约 {r.get('toll_yuan', '—')} 元（离线估算，精确值需高德 API）"
            )

        for day in range(1, request.days + 1):
            pool_data = self._resolve_day_pool(day, request)
            pool = pool_data["pool"]
            resolved = pool_data["resolved"]
            city = pool["city"]
            theme = pool.get("theme", "")
            day_plan = DayPlan(day=day, city=city, theme=theme)
            cursor = 8 * 60

            drive_seg = pool.get("drive_segment")
            if drive_seg and request.mode == "self_drive":
                cursor = self._add_drive_activity(
                    day_plan,
                    drive_seg["from"],
                    drive_seg["to"],
                    request,
                    cursor,
                )
                if float(drive_seg.get("distance_km", 0)) > 450:
                    warnings.append(
                        f"第{day}天驾驶 {drive_seg['distance_km']}km 偏长，建议中途休息"
                    )

            attractions = resolved.get("attractions", [])
            n_attr = 2 if "自驾" not in theme and theme not in ("休整美食", "自由活动") else 1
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

            restaurants = resolved.get("restaurants", [])
            if restaurants:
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

            if day < request.days:
                hotels = resolved.get("hotels", [])
                if hotels:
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
                elif city not in DEEP_CITIES:
                    day_plan.activities.append(
                        Activity(
                            type="accommodation",
                            name=f"{city}（请自行预订住宿）",
                            start_time="20:00",
                            end_time="08:00",
                            cost=0,
                            notes="浅覆盖城市暂无酒店库",
                        )
                    )

            plan.days.append(day_plan)

        plan.total_cost = sum(a.cost for d in plan.days for a in d.activities)
        plan.warnings = warnings
        return plan

    def _plan_gz_cd(self, request: TripRequest) -> TravelPlan:
        """Original 16-day Guangzhou → Chengdu template."""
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
            cursor = 8 * 60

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
            elif day == 16 and request.mode == "self_drive":
                routes = self.tools.get_intercity_routes(
                    request.destination, request.origin, mode="drive", limit=1
                )["routes"]
                if routes:
                    r = routes[0]
                    day_plan.drive_km = float(r.get("distance_km", 1650))
                    day_plan.drive_notes = "成都→广州 返程（可拆分为多天）"
                    warnings.append("16天单日返程1650km不现实，建议改为航班/高铁或增加缓冲日")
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
