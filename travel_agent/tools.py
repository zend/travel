from __future__ import annotations

from typing import Any, Optional

from travel_agent.data_store import TravelDataStore
from travel_agent.models import TripRequest


class AgentTools:
    """Tool layer exposed to the planner agent."""

    def __init__(self, store: TravelDataStore):
        self.store = store

    def search_poi(
        self,
        city: str,
        category: str = "attraction",
        limit: int = 20,
        max_price: Optional[float] = None,
        level: Optional[str] = None,
    ) -> dict[str, Any]:
        items = self.store.search_poi(city, category, limit, max_price, level)
        return {"count": len(items), "items": items}

    def get_poi_detail(self, poi_id: str) -> dict[str, Any]:
        poi = self.store.get_poi(poi_id)
        if not poi:
            return {"error": f"POI not found: {poi_id}"}
        return poi

    def get_intercity_routes(
        self,
        origin: str,
        destination: str,
        mode: str = "drive",
        limit: int = 5,
    ) -> dict[str, Any]:
        routes = self.store.get_intercity(origin, destination, mode, limit)
        return {"origin": origin, "destination": destination, "mode": mode, "routes": routes}

    def get_daily_candidate_pool(self, day: int) -> dict[str, Any]:
        pool = self.store.get_daily_pool(day)
        resolved = self.store.resolve_candidates(pool)
        return {"pool": pool, "resolved": resolved}

    def get_city_transport_hubs(self, city: str) -> dict[str, Any]:
        return {"city": city, "hubs": self.store.get_city_hubs(city)}

    def get_drive_constraints(self) -> dict[str, Any]:
        return self.store.drive_defaults

    def search_attraction_knowledge(
        self, city: str, keyword: str, limit: int = 5
    ) -> dict[str, Any]:
        chunks = self.store.search_chunks(city, keyword, limit)
        return {"city": city, "keyword": keyword, "chunks": chunks}

    def describe_tools(self) -> list[dict[str, str]]:
        return [
            {
                "name": "search_poi",
                "description": "按城市与类别搜索 POI（attraction/restaurant/hotel）",
            },
            {
                "name": "get_poi_detail",
                "description": "按 poi_id 获取 POI 详情",
            },
            {
                "name": "get_intercity_routes",
                "description": "查询城际路线（drive/train/airplane）",
            },
            {
                "name": "get_daily_candidate_pool",
                "description": "获取某天的候选景点/餐厅/酒店池",
            },
            {
                "name": "get_city_transport_hubs",
                "description": "获取城市机场/火车站枢纽",
            },
            {
                "name": "get_drive_constraints",
                "description": "获取自驾约束与费用参考",
            },
            {
                "name": "search_attraction_knowledge",
                "description": "检索景点知识文本块",
            },
        ]

    def call(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        fn = getattr(self, tool_name, None)
        if fn is None or tool_name in ("call", "describe_tools"):
            return {"error": f"Unknown tool: {tool_name}"}
        return fn(**kwargs)
