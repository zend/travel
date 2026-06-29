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
        province: Optional[str] = None,
        coverage_tier: Optional[str] = None,
    ) -> dict[str, Any]:
        items = self.store.search_poi(
            city, category, limit, max_price, level, province, coverage_tier
        )
        return {"count": len(items), "items": items}

    def search_attractions(
        self,
        province: Optional[str] = None,
        city: Optional[str] = None,
        level: Optional[str] = None,
        keyword: Optional[str] = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        items = self.store.search_attractions(province, city, level, keyword, limit)
        return {
            "province": province,
            "city": city,
            "level": level,
            "keyword": keyword,
            "count": len(items),
            "items": items,
        }

    def list_cities(
        self,
        province: Optional[str] = None,
        deep_only: bool = False,
        limit: int = 100,
    ) -> dict[str, Any]:
        cities = self.store.list_cities(province, deep_only, limit)
        return {"count": len(cities), "cities": cities}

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
        self,
        keyword: str,
        city: Optional[str] = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        chunks = self.store.search_chunks(city, keyword, limit)
        return {"city": city, "keyword": keyword, "chunks": chunks}

    def get_coverage_summary(self) -> dict[str, Any]:
        return self.store.manifest()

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
                "name": "search_attractions",
                "description": "全国景点搜索（可按省/市/等级/关键词筛选）",
            },
            {
                "name": "list_cities",
                "description": "列出有景点数据的城市（可按省筛选，或仅深覆盖城市）",
            },
            {
                "name": "get_coverage_summary",
                "description": "获取数据覆盖统计（A档全国浅覆盖 + ChinaTravel 10城深覆盖）",
            },
            {
                "name": "search_attraction_knowledge",
                "description": "检索景点知识文本块（city 可选）",
            },
        ]

    def call(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        fn = getattr(self, tool_name, None)
        if fn is None or tool_name in ("call", "describe_tools"):
            return {"error": f"Unknown tool: {tool_name}"}
        return fn(**kwargs)
