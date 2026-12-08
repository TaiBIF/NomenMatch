# 使用方式（在 repo 根目錄執行）
# python3 ./v2/scripts/generate_source-COL.py -i [Taxon.tsv 路徑] -d [來源檔案下載日期 YYYY-MM-DD] -c "[citation]"
# 資料量大，建議在本地端執行，產生的 csv 再傳到主機的 v2/source-data
#
# 匯入前必須先清掉舊的 col 資料(importChecklistToSolr.php 不設 id、由 Solr 產生 UUID,不清會重複):
# docker compose -f production.yml exec -u 0 php bash -c 'cd /code/v2/workspace && php clean_source.php col'
# docker compose -f production.yml exec -d -u 0 php bash -c '(cd /code/v2/workspace && nohup php importChecklistToSolr.php ../source-data/source_col_YYYYMMDD.csv col &> /code/output_col)'
#
# 範例：
# nohup python3 ./v2/scripts/generate_source-COL.py -i Taxon.tsv -d 2026-01-13 -c "Bánki, O., ... (2026). Catalogue of Life (2026-01-16 XR). Catalogue of Life Foundation, Amsterdam, Netherlands. https://doi.org/10.48580/dgw64" &

import csv
import argparse
from datetime import date

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description='處理 COL 物種資料')
parser.add_argument('--input', '-i', required=True, help='輸入 Taxon.tsv 檔案路徑')
parser.add_argument('--date', '-d', required=True, help='來源檔案版本日期 (YYYY-MM-DD)')
parser.add_argument('--citation', '-c', required=True, help='引用文字')
parser.add_argument('--no-sources', action='store_true',
                    help='不更新 v2/source-data/sources.csv（預設會更新 col 那一列）')
args = parser.parse_args()

today_str = date.today().strftime("%Y%m%d")
output_csv = f'./v2/source-data/source_col_{today_str}.csv'
sources_csv = './v2/source-data/sources.csv'

# COL 的 TSV 沒有用引號包欄位,但有些名稱本身含雙引號(如 "Candidatus …")。
# pandas 預設會把雙引號當成欄位包圍符號,一路讀到下一個雙引號、把中間的 tab 和換行都吞掉,
# 造成大量資料無聲消失(例:Passer Brisson, 1760)。所以必須 QUOTE_NONE。
# keep_default_na=False:避免 "NA"、"None" 等字串被當成空值
df = pd.read_table(args.input, sep='\t', quoting=csv.QUOTE_NONE, dtype=str,
                   keep_default_na=False, na_values=[''], usecols=[
    'dwc:taxonID', 'dwc:acceptedNameUsageID', 'dwc:scientificName',
    'dwc:taxonRank', 'dwc:scientificNameAuthorship', 'dwc:taxonomicStatus',
    'dwc:kingdom', 'dwc:phylum', 'dwc:class', 'dwc:order', 'dwc:family', 'dwc:genus'
])

# 筆數檢查:讀進來的列數要等於檔案行數 - 1(標題列)
with open(args.input, 'rb') as f:
    n_lines = sum(1 for _ in f) - 1
print(f'檔案資料行數 {n_lines}、讀入 {len(df)} 筆')
if n_lines != len(df):
    raise SystemExit('筆數不符,請檢查來源檔(可能有欄位內含換行或 tab)')

df = df.replace({np.nan: None})

# 處理 simple_name：學名去掉命名者
df['simple_name'] = df.apply(
    lambda x: x['dwc:scientificName'].replace(x['dwc:scientificNameAuthorship'], '').strip()
    if x['dwc:scientificName'] and x['dwc:scientificNameAuthorship']
    else (x['dwc:scientificName'].strip() if x['dwc:scientificName'] else None),
    axis=1
)

df['common_name_c'] = None

# 欄位順序（對應 importChecklistToSolr.php 的來源格式）
df = df[[
    'dwc:taxonID', 'dwc:acceptedNameUsageID', 'dwc:scientificName',
    'dwc:taxonID', 'dwc:acceptedNameUsageID', 'common_name_c', 'dwc:taxonRank',
    'dwc:genus', 'dwc:family', 'dwc:order', 'dwc:class', 'dwc:phylum', 'dwc:kingdom',
    'simple_name', 'dwc:taxonomicStatus'
]]

df = df.replace({np.nan: None})

df.to_csv(output_csv, sep='\t', header=None, index=False)
print(f'已輸出 {output_csv}')

# 更新 sources.csv（col 這一列不存在就新增）
if not args.no_sources:
    source = pd.read_table(sources_csv, sep='\t', header=None, dtype=str, keep_default_na=False)
    if not (source[0] == 'col').any():
        source = pd.concat([source, pd.DataFrame({0: ['col']})], ignore_index=True)

    source.loc[source[0] == 'col', 1] = 'COL'
    source.loc[source[0] == 'col', 2] = 'https://www.catalogueoflife.org/data/taxon/'
    source.loc[source[0] == 'col', 3] = args.citation
    source.loc[source[0] == 'col', 4] = 'https://www.catalogueoflife.org/data/download'
    source.loc[source[0] == 'col', 5] = args.date

    source.to_csv(sources_csv, sep='\t', header=None, index=None)
    print(f'已更新 {sources_csv}')

print('完成')