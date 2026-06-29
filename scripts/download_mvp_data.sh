#!/usr/bin/env bash
# 下载广→成自驾规划 MVP 最小数据集
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="$ROOT/data"
export PATH="${HOME}/.local/bin:${PATH}"

pip install -q huggingface_hub gdown pandas openpyxl

mkdir -p "$DATA/scenic-spots" "$DATA/chinatravel-sandbox" "$DATA/road-network" "$DATA/reference" "$DATA/_downloads"

echo "[1/6] ChinaTravel 查询样例 (HuggingFace)..."
python3 - <<PY
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="LAMDA-NeSy/ChinaTravel",
    repo_type="dataset",
    local_dir="${DATA}/chinatravel-queries",
    allow_patterns=["*.csv", "README.md"],
)
PY

echo "[2/6] ChinaTravel 沙箱 database (Google Drive)..."
gdown --folder "https://drive.google.com/drive/folders/1bJ7jA5cfExO_NKxKfi9qgcxEbkYeSdAU" -O "$DATA/_downloads/chinatravel-db"
unzip -qo "$DATA/_downloads/chinatravel-db/database.zip" -d "$DATA/chinatravel-sandbox"

echo "[3/6] 5A 景区 JSON..."
curl -fsSL -o "$DATA/scenic-spots/5A.json" "https://raw.githubusercontent.com/Airmole/sight/main/data/5A.json"
curl -fsSL -o "$DATA/scenic-spots/5A_simple.json" "https://raw.githubusercontent.com/Airmole/sight/main/data/5A_simple.json"

echo "[4/6] A级景区 2023 全国 (gitcode)..."
TMP=$(mktemp -d)
git clone --depth 1 https://gitcode.com/Universal-Tool/de21c.git "$TMP/a-level"
ZIP=$(find "$TMP" -name '2023年全国A级景区数据.zip' | head -1)
unzip -qo "$ZIP" -d "$TMP/extracted"
XLSX=$(find "$TMP/extracted" -name '2023年全国A级景区数据.xlsx' | head -1)
python3 - <<PY
import json
import re
import pandas as pd
from pathlib import Path

def normalize_city(raw: str) -> str:
    city = str(raw).strip()
    for suffix in ("市", "地区", "盟"):
        if city.endswith(suffix):
            city = city[: -len(suffix)]
    if city.endswith("自治州"):
        city = city[: -3]
        for ethnic in (
            "藏族羌族", "土家族苗族", "苗族侗族", "布依族苗族", "哈尼族彝族",
            "壮族苗族", "傣族景颇族", "傈僳族", "蒙古族藏族自治州", "朝鲜族",
            "回族", "蒙古族", "壮族", "彝族", "傣族", "白族", "羌族",
        ):
            city = city.replace(ethnic, "")
        return city.rstrip("族") or city
    return city

df = pd.read_excel("${XLSX}")
df = df.loc[:, ~df.columns.str.contains('^Unnamed')]
out = Path("${DATA}/scenic-spots")
ref = Path("${DATA}/reference")

# A档：全国 14847 条
df.to_csv(out / 'a-level-national.csv', index=False, encoding='utf-8-sig')

# 走廊子集（向后兼容）
provinces = ['广东', '四川', '重庆', '贵州', '湖南', '广西', '云南']
df[df['所属省份'].isin(provinces)].to_csv(out / 'a-level-route-corridor.csv', index=False, encoding='utf-8-sig')
for p in ['广东', '四川', '重庆']:
    df[df['所属省份'] == p].to_csv(out / f'a-level-{p}.csv', index=False, encoding='utf-8-sig')

# 地级市枢纽坐标（景点质心）
work = df.copy()
work['city_norm'] = work['所属城市'].map(normalize_city)
work['lat'] = work['坐标(GCJ02)Lat']
work['lon'] = work['坐标(GCJ02)Lng']
work = work.dropna(subset=['lat', 'lon'])
centers = (
    work.groupby(['city_norm', '所属省份'], as_index=False)
    .agg(lat=('lat', 'mean'), lon=('lon', 'mean'), attraction_count=('景区名称', 'count'))
    .rename(columns={'city_norm': 'city', '所属省份': 'province'})
    .sort_values(['province', 'city'])
)
centers.to_csv(ref / 'city_centers.csv', index=False, encoding='utf-8-sig')

manifest = {
    "tier": "A",
    "national_attractions": len(df),
    "provinces": int(df['所属省份'].nunique()),
    "cities": len(centers),
    "source": "2023年全国A级景区数据.xlsx",
}
(out / 'national_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
print('national rows', len(df), 'city centers', len(centers))
PY
rm -rf "$TMP"

echo "[5/6] OSM 路网 (广东+四川, 仅道路层, 可选约650MB)..."
cd "$DATA/road-network"
for prov in guangdong sichuan; do
  if [ ! -f "$prov/gis_osm_roads_free_1.shp" ]; then
    curl -fsSL -O "https://download.geofabrik.de/asia/china/${prov}-latest-free.shp.zip"
    unzip -qo "${prov}-latest-free.shp.zip" -d "$prov"
    find "$prov" -type f ! -name 'gis_osm_roads_free_1.*' -delete
    rm -f "${prov}-latest-free.shp.zip"
  fi
done

echo "[6/6] 中国城市行政区划..."
curl -fsSL -o "$DATA/reference/china_cities.csv" \
  "https://raw.githubusercontent.com/modood/Administrative-divisions-of-China/master/dist/cities.csv"
curl -fsSL -o "$DATA/reference/china_cities.json" \
  "https://raw.githubusercontent.com/modood/Administrative-divisions-of-China/master/dist/cities.json"
curl -fsSL -o "$DATA/reference/provinces.csv" \
  "https://raw.githubusercontent.com/modood/Administrative-divisions-of-China/master/dist/provinces.csv"
curl -fsSL -o "$DATA/reference/provinces.json" \
  "https://raw.githubusercontent.com/modood/Administrative-divisions-of-China/master/dist/provinces.json"

rm -rf "$DATA/_downloads"
echo "Done. See ${DATA}/README.md"
