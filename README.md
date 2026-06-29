# travel

广州 → 成都 16 天长途旅行规划（自驾 / 公共交通）

## 快速开始

```bash
# 1. 下载原始数据（若尚未下载）
bash scripts/download_mvp_data.sh

# 2. 安装依赖
pip install -r requirements.txt

# 3. 预处理 → SQLite + 索引 + 16天候选池
python3 scripts/preprocess_for_agent.py

# 4. 运行规划 Agent
python3 scripts/run_agent.py --days 16 --people 2 --mode self_drive

# 查看某天候选池与 Tool 轨迹
python3 scripts/run_agent.py --explain-day 9
```

输出计划：`output/plan_gz_cd_16d.json`

## 架构

```
scripts/preprocess_for_agent.py   # 原始数据 → data/processed/
scripts/run_agent.py              # 消费 Agent CLI

travel_agent/
  preprocess.py    # POI 融合、索引、SQLite、daily_pools
  data_store.py    # 查询层
  tools.py         # Agent Tool 接口
  planner.py       # 规则排程器
  validator.py     # 计划校验
  agent.py         # TravelPlannerAgent 编排
```

## 预处理产物

| 文件 | 说明 |
|------|------|
| `data/processed/travel.db` | SQLite 主库 |
| `data/processed/intercity_index.json` | 城际 OD 索引 |
| `data/processed/daily_pools/day_XX.json` | 每日候选 POI |
| `data/processed/poi_chunks.jsonl` | RAG 知识块 |

## Agent Tools

- `search_poi` / `get_poi_detail`
- `get_intercity_routes`
- `get_daily_candidate_pool`
- `get_city_transport_hubs`
- `get_drive_constraints`
- `search_attraction_knowledge`

## 数据覆盖

- **深覆盖（吃住行）**：ChinaTravel 沙箱 10 城 — 北京、上海、广州、深圳、杭州、南京、苏州、武汉、成都、重庆
- **浅覆盖（景点）**：全国 14,847 条 A 级景区，336 个地级市

## 原始数据

见 [data/README.md](data/README.md)
