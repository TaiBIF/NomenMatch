# 使用方式（在 repo 根目錄執行）
# python3 ./scripts/generate_source-GBIF.py -i [Taxon.tsv 路徑] -d [來源檔案下載日期 YYYY-MM-DD]
# GBIF Backbone: https://www.gbif.org/dataset/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c
# 資料量大（約 690 萬筆），建議在本地端執行，產生的 csv 再傳到主機的 v2/source-data
#
# 匯入前必須先清掉舊的 gbif 資料(importChecklistToSolr.php 不設 id、由 Solr 產生 UUID,不清會重複):
# docker compose -f production.yml exec -u 0 php bash -c 'cd /code/v2/workspace && php clean_source.php gbif'
# docker compose -f production.yml exec -d -u 0 php bash -c '(cd /code/v2/workspace && nohup php importChecklistToSolr.php ../source-data/source_gbif_YYYYMMDD.csv gbif &> /code/output_gbif)'
#
# 範例：
# python3 ./scripts/generate_source-GBIF.py -i ~/Downloads/backbone/Taxon.tsv -d 2025-01-01

import csv
import argparse
from datetime import date

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description='處理 GBIF Backbone 物種資料')
parser.add_argument('--input', '-i', required=True, help='輸入 Taxon.tsv 檔案路徑')
parser.add_argument('--date', '-d', required=True, help='來源檔案版本日期 (YYYY-MM-DD)')
parser.add_argument('--citation', '-c', default=None,
                    help='引用文字（不給的話使用預設的 GBIF Backbone 引用格式，accessed 日期用 --date）')
parser.add_argument('--no-sources', action='store_true',
                    help='不更新 v2/source-data/sources.csv（預設會更新 gbif 那一列）')
args = parser.parse_args()

citation = args.citation or (
    'GBIF Secretariat (2022). GBIF Backbone Taxonomy. '
    f'Checklist dataset https://doi.org/10.15468/39omei accessed via GBIF.org on {args.date}.'
)

today_str = date.today().strftime("%Y%m%d")
output_csv = f'./v2/source-data/source_gbif_{today_str}.csv'
sources_csv = './v2/source-data/sources.csv'

# 與 COL 相同：QUOTE_NONE 避免名稱中的雙引號吞掉後面的資料，並以 dtype=str 保留原始 ID 文字
df = pd.read_table(args.input, sep='\t', quoting=csv.QUOTE_NONE, dtype=str,
                   keep_default_na=False, na_values=[''], usecols=[
    'taxonID', 'acceptedNameUsageID', 'scientificName', 'taxonRank',
    'parentNameUsageID', 'canonicalName',
    'kingdom', 'phylum', 'class', 'order', 'family', 'genus', 'taxonomicStatus'
])

# 筆數檢查:讀進來的列數要等於檔案行數 - 1(標題列)
with open(args.input, 'rb') as f:
    n_lines = sum(1 for _ in f) - 1
print(f'檔案資料行數 {n_lines}、讀入 {len(df)} 筆')
if n_lines != len(df):
    raise SystemExit('筆數不符,請檢查來源檔(可能有欄位內含換行或 tab)')

df = df.replace({np.nan: None})

df['common_name_c'] = None

# 沒有 canonicalName 的用 scientificName 代替
no_canonical = df['canonicalName'].isnull()
df.loc[no_canonical, 'canonicalName'] = df.loc[no_canonical, 'scientificName']

# 欄位順序（對應 importChecklistToSolr.php 的來源格式）
df = df[[
    'taxonID', 'acceptedNameUsageID', 'scientificName',
    'taxonID', 'acceptedNameUsageID', 'common_name_c', 'taxonRank',
    'genus', 'family', 'order', 'class', 'phylum', 'kingdom',
    'canonicalName', 'taxonomicStatus'
]]

df = df.replace({np.nan: None})

df.to_csv(output_csv, sep='\t', header=None, index=False)
print(f'已輸出 {output_csv}')

# 更新 sources.csv（gbif 這一列不存在就新增）
if not args.no_sources:
    source = pd.read_table(sources_csv, sep='\t', header=None, dtype=str, keep_default_na=False)
    if not (source[0] == 'gbif').any():
        source = pd.concat([source, pd.DataFrame({0: ['gbif']})], ignore_index=True)

    source.loc[source[0] == 'gbif', 1] = 'GBIF'
    source.loc[source[0] == 'gbif', 2] = 'https://api.gbif.org/v1/species/'
    source.loc[source[0] == 'gbif', 3] = citation
    source.loc[source[0] == 'gbif', 4] = 'https://www.gbif.org/dataset/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c'
    source.loc[source[0] == 'gbif', 5] = args.date

    source.to_csv(sources_csv, sep='\t', header=None, index=None)
    print(f'已更新 {sources_csv}')

print('完成')