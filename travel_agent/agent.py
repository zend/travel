from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from travel_agent.data_store import TravelDataStore
from travel_agent.models import TripRequest, TravelPlan
from travel_agent.planner import RuleBasedPlanner
from travel_agent.tools import AgentTools
from travel_agent.validator import PlanValidator


class TravelPlannerAgent:
    """
    Consumes preprocessed travel data via tools and produces validated itineraries.

    The agent runs a transparent tool-calling loop (logged steps) then validates output.
    Optional LLM refinement can be added later via refine_with_llm().
    """

    def __init__(self, db_path: Path | None = None):
        self.store = TravelDataStore(db_path)
        self.tools = AgentTools(self.store)
        self.planner = RuleBasedPlanner(self.tools)
        self.validator = PlanValidator(self.store)
        self.tool_log: list[dict[str, Any]] = []

    def _log_tool(self, name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
        summary = {
            "tool": name,
            "args": args,
            "ok": "error" not in result,
        }
        if name == "search_poi":
            summary["count"] = result.get("count", 0)
        elif name == "get_intercity_routes":
            summary["routes"] = len(result.get("routes", []))
        elif name == "get_daily_candidate_pool":
            summary["city"] = result.get("pool", {}).get("city")
        self.tool_log.append(summary)

    def run_tool(self, name: str, **kwargs: Any) -> dict[str, Any]:
        result = self.tools.call(name, **kwargs)
        self._log_tool(name, kwargs, result)
        return result

    def plan_trip(
        self,
        origin: str = "广州",
        destination: str = "成都",
        days: int = 16,
        people: int = 2,
        mode: str = "self_drive",
        budget: Optional[float] = None,
    ) -> dict[str, Any]:
        self.tool_log = []
        request = TripRequest(
            origin=origin,
            destination=destination,
            days=days,
            people=people,
            mode=mode,
            budget=budget,
        )

        # Agent-style prefetch: constraints + sample routes + day1 pool
        self.run_tool("get_drive_constraints")
        self.run_tool(
            "get_intercity_routes",
            origin=origin,
            destination=destination,
            mode="drive" if mode == "self_drive" else "train",
        )
        self.run_tool("get_city_transport_hubs", city=origin)
        self.run_tool("get_city_transport_hubs", city=destination)
        self.run_tool(
            "search_attractions",
            city=origin,
            limit=5,
        )
        self.run_tool(
            "search_attractions",
            city=destination,
            limit=5,
        )
        if origin == "广州" and destination == "成都" and days == 16:
            self.run_tool("get_daily_candidate_pool", day=1)

        travel_plan: TravelPlan = self.planner.plan(request)
        validation = self.validator.validate(travel_plan)
        travel_plan.total_cost = validation["total_cost"]

        return {
            "plan": travel_plan.to_dict(),
            "validation": validation,
            "tool_calls": self.tool_log,
            "manifest": self.store.manifest(),
        }

    def export_plan(self, result: dict[str, Any], output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return output_path

    def explain_day(self, day: int) -> dict[str, Any]:
        pool = self.run_tool("get_daily_candidate_pool", day=day)
        city = pool["pool"]["city"]
        self.run_tool("search_poi", city=city, category="attraction", limit=5)
        return pool
