from __future__ import annotations

from typing import Any

from travel_agent.data_store import TravelDataStore
from travel_agent.models import Activity, DayPlan, TravelPlan, TripRequest


class PlanValidator:
    def __init__(self, store: TravelDataStore):
        self.store = store

    def validate(self, plan: TravelPlan) -> dict[str, Any]:
        errors: list[str] = []
        warnings: list[str] = list(plan.warnings)
        total_cost = 0.0

        defaults = self.store.drive_defaults.get("constraints", {})
        max_plain = defaults.get("max_daily_drive_km_plain", 450)
        max_mountain = defaults.get("max_daily_drive_km_mountain", 280)

        if len(plan.days) != plan.request.days:
            errors.append(
                f"天数不匹配：计划 {len(plan.days)} 天，请求 {plan.request.days} 天"
            )

        for day in plan.days:
            day_cost = sum(a.cost for a in day.activities)
            total_cost += day_cost

            if plan.request.mode == "self_drive" and day.drive_km > max_plain:
                warnings.append(
                    f"第{day.day}天驾驶 {day.drive_km}km 超过平原建议上限 {max_plain}km"
                )
            if day.city in ("成都", "重庆") and day.drive_km > max_mountain:
                warnings.append(
                    f"第{day.day}天山区驾驶 {day.drive_km}km 偏多，建议不超过 {max_mountain}km"
                )

            attractions = [a for a in day.activities if a.type == "attraction"]
            if not attractions and day.day not in (1, 16):
                warnings.append(f"第{day.day}天没有安排景点")

            for act in day.activities:
                if act.poi_id:
                    poi = self.store.get_poi(act.poi_id)
                    if not poi:
                        errors.append(f"第{day.day}天 POI 不存在: {act.poi_id}")
                    elif poi["city"] != day.city and act.type == "attraction":
                        warnings.append(
                            f"第{day.day}天景点 {act.name} 登记城市为 {poi['city']}，当日城市 {day.city}"
                        )
                    if poi and poi.get("shuttle_required") and plan.request.mode == "self_drive":
                        warnings.append(
                            f"第{day.day}天 {act.name} 需换乘景区交通，请预留时间"
                        )

            hotels = [a for a in day.activities if a.type == "accommodation"]
            if not hotels and day.day < plan.request.days:
                warnings.append(f"第{day.day}天未安排住宿")

        if plan.request.budget is not None and total_cost > plan.request.budget:
            errors.append(
                f"总费用 {total_cost:.0f} 元超过预算 {plan.request.budget:.0f} 元"
            )

        passed = len(errors) == 0
        return {
            "passed": passed,
            "errors": errors,
            "warnings": warnings,
            "total_cost": round(total_cost, 2),
        }
