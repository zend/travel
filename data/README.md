# 广→成 16 天自驾规划 · 最小必要数据集

下载时间：2026-06-29

本目录包含一期 MVP 所需的**可离线使用**数据。实时驾车路径（里程/过路费/路况）仍需后续接入高德 API。

## 目录结构

```
data/
├── chinatravel-sandbox/     # ChinaTravel 10城 POI + 城际交通（核心）
│   ├── database/            # 完整沙箱（北京/上海/广州/深圳/杭州/南京/苏州/武汉/成都/重庆）
│   └── subset/              # 广/成/渝 精简子集（向后兼容）
├── scenic-spots/            # 景区名录
│   ├── 5A.json
│   ├── a-level-national.csv         # 全国 A 级景区 14847 条（A档）
│   ├── national_manifest.json       # 全国景区统计
│   ├── a-level-广东.csv
│   ├── a-level-四川.csv
│   ├── a-level-重庆.csv
│   └── a-level-route-corridor.csv   # 粤川渝黔湘桂滇 4107 条
├── chinatravel-queries/     # 规划查询样例（HuggingFace）
│   ├── *.csv
│   ├── subset_gz_cd/        # 广州↔成都 查询 12 条
│   └── subset_corridor_all.csv
├── road-network/            # OSM 路网（离线）
│   ├── guangdong/gis_osm_roads_free_1.*
│   └── sichuan/gis_osm_roads_free_1.*
├── rules/                   # 规划规则（手工整理）
│   ├── scenic_vehicle_access.json
│   └── drive_planning_defaults.json
└── reference/
    ├── china_cities.csv
    ├── china_cities.json
    ├── provinces.csv
    ├── provinces.json
    └── city_centers.csv             # 345 城景点质心坐标
```

## 各数据集说明

| 数据 | 路径 | 规模 | 用途 |
|------|------|------|------|
| **ChinaTravel 沙箱** | `chinatravel-sandbox/database/` | ~5.4MB | 景点/餐厅/酒店/地铁/城际列车航班 |
| **广成渝子集** | `chinatravel-sandbox/subset/` | ~2MB | 快速加载广州成都重庆 POI |
| **A级景区 全国** | `scenic-spots/a-level-national.csv` | 14847 条 / 31 省 / 345 城 | A档全国景点浅覆盖 |
| **城市枢纽坐标** | `reference/city_centers.csv` | 345 城 | 地级市中心（景点质心） |
| **A级景区 2023** | `scenic-spots/a-level-*.csv` | 四川895/广东597/重庆272 | 分省子集（向后兼容） |
| **5A景区** | `scenic-spots/5A.json` | 全国5A | 高优先级景点 |
| **查询样例** | `chinatravel-queries/` | 广州→成都 12条 | 测试规划器 |
| **OSM路网** | `road-network/` | ~650MB | 离线道路分析（无实时路况） |
| **自驾规则** | `rules/` | 手工 | 景区停车/换乘、日里程上限 |

## 子集字段速查

### attractions_*.csv（ChinaTravel）
`name, type, lat, lon, opentime, endtime, price, recommendmintime, recommendmaxtime`

### accommodations_*.csv
`name, hotelname_en, featurehoteltype, lat, lon, price, numbed`

### intercity_gz_cd_cq.json
`trains`（1526条广成渝相关车次）、`airplanes`（60条航班）

### a-level-*.csv
`景区名称, 等级, 所属省份, 所属城市, 地址, 坐标(WGS84)...`

## 尚未包含（需 API）

- 驾车路径规划（里程、耗时、过路费）→ 高德 `v5/direction/driving`
- 加油站 / 服务区 POI → 高德 POI 搜索
- 实时路况 / 封路 → 高德交通态势 API

配置模板见 `rules/drive_planning_defaults.json` 中的 `data_gaps_require_api`。

## 数据来源

| 数据集 | 来源 | 许可 |
|--------|------|------|
| ChinaTravel database | [Google Drive](https://drive.google.com/drive/folders/1bJ7jA5cfExO_NKxKfi9qgcxEbkYeSdAU) | 学术研究（见 ChinaTravel 论文） |
| ChinaTravel queries | [HuggingFace](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel) | CC BY-NC-SA 4.0 |
| A级景区 2023 | [AtomGit/gitcode](https://gitcode.com/Universal-Tool/de21c) | 开放分享 |
| 5A景区 | [Airmole/sight](https://github.com/Airmole/sight) | MIT |
| OSM路网 | [Geofabrik](https://download.geofabrik.de/asia/china/) | ODbL |
| 行政区划 | [modood/Administrative-divisions-of-China](https://github.com/modood/Administrative-divisions-of-China) | MIT |

## 更新命令

```bash
bash scripts/download_mvp_data.sh
```
