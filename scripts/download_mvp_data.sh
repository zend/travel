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

echo "[4/6] A级景区 2023 (gitcode)..."
TMP=$(mktemp -d)
git clone --depth 1 https://gitcode.com/Universal-Tool/de21c.git "$TMP/a-level"
XLSX=$(find "$TMP" -name '2023年全国A级景区数据.xlsx' | head -1)
python3 - <<PY
import pandas as pd
from pathlib import Path
df = pd.read_excel("${XLSX}")
df = df.loc[:, ~df.columns.str.contains('^Unnamed')]
provinces = ['广东', '四川', '重庆', '贵州', '湖南', '广西', '云南']
out = Path("${DATA}/scenic-spots")
filtered = df[df['所属省份'].isin(provinces)]
filtered.to_csv(out / 'a-level-route-corridor.csv', index=False, encoding='utf-8-sig')
for p in ['广东', '四川', '重庆']:
    df[df['所属省份'] == p].to_csv(out / f'a-level-{p}.csv', index=False, encoding='utf-8-sig')
print('scenic corridor rows', len(filtered))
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

rm -rf "$DATA/_downloads"
echo "Done. See ${DATA}/README.md"
