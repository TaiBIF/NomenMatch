# 產生 NomenMatch backbone 匯入檔（GBIF / COL / TBN / WoRMS 共用）
#
# 使用方式（在 repo 根目錄執行；資料量大，建議在本地端跑，再把產生的兩個檔案傳到主機的 v2/source-data）
#   python3 ./v2/scripts/generate_source.py -s gbif  -i [Taxon.tsv]   -d [版本日期 YYYY-MM-DD]
#   python3 ./v2/scripts/generate_source.py -s col   -i [Taxon.tsv]   -d [版本日期] -c "[citation]"
#   python3 ./v2/scripts/generate_source.py -s tbn   -i [TBN 名錄 csv] -d [下載日期]
#   python3 ./v2/scripts/generate_source.py -s worms -i [Taxon.tsv]   -d [版本日期] -c "[citation]"
#
# 輸出（今天日期 YYYYMMDD）：
#   v2/source-data/source_{source}_{YYYYMMDD}.csv         匯入檔（tab 分隔、無標題，20 欄，見 OUTPUT_COLUMNS）
#   v2/source-data/source_{source}_{YYYYMMDD}.csv.source  這個來源在 sources.csv 的那一列，
#                                                         切換（v2/workspace/source_batch.sh activate）時才寫進 sources.csv
#
# 匯入與切換見 v2/workspace/source_batch.sh。

import argparse
import csv
import re
from datetime import date

import numpy as np
import pandas as pd

# 匯入檔欄位順序（對應 importChecklistToSolr.php 的 $vals[0]～$vals[19]）
OUTPUT_COLUMNS = [
    'namecode', 'accepted_namecode', 'scientific_name', 'url_id', 'accepted_url_id',
    'common_name_c', 'taxon_rank', 'genus', 'family', 'order', 'class', 'phylum', 'kingdom',
    'simple_name', 'name_status', 'alternative_name_c',
    'bio_group', 'is_in_taiwan', 'parent_taxon_id',  # 只有 taicol_2 使用，backbone 留空
    'author',
]

HIGHER_RANKS = ['kingdom', 'phylum', 'class', 'order', 'family', 'genus']

# sources.csv 的欄位：id、顯示名稱、單筆連結前綴、引用、資料來源網址、版本日期
SOURCE_META = {
    'gbif': ('GBIF', 'https://api.gbif.org/v1/species/',
             'https://www.gbif.org/dataset/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c'),
    'col': ('COL', 'https://www.catalogueoflife.org/data/taxon/',
            'https://www.catalogueoflife.org/data/download'),
    'tbn': ('TBN', 'https://www.tbn.org.tw/taxa/', 'https://www.tbn.org.tw/'),
    'worms': ('WoRMS', 'https://www.marinespecies.org/aphia.php?p=taxdetails&id=',
              'https://www.marinespecies.org/'),
}


def read_dwc_tsv(path, usecols):
    """DwC 的 Taxon.tsv：沒有用引號包欄位，但名稱本身可能含雙引號，必須 QUOTE_NONE，
    否則 pandas 會把雙引號之間的 tab、換行吞掉，資料無聲消失。
    keep_default_na=False：避免 "NA"、"None" 等名稱被當成空值。"""
    df = pd.read_table(path, sep='\t', quoting=csv.QUOTE_NONE, dtype=str,
                       keep_default_na=False, na_values=[''], usecols=usecols)
    with open(path, 'rb') as f:
        n_lines = sum(1 for _ in f) - 1
    print(f'檔案資料行數 {n_lines}、讀入 {len(df)} 筆')
    if n_lines != len(df):
        raise SystemExit('筆數不符，請檢查來源檔（可能有欄位內含換行或 tab）')
    return df.replace({np.nan: None})


def strip_author(name, author):
    """學名去掉命名者，得到 simple_name"""
    if not name:
        return None
    if author:
        return name.replace(author, '').strip()
    return name.strip()


def join_name_author(name, author):
    if name and author and author not in name:
        return f'{name} {author}'
    return name


# ---------- 各來源 ----------

def build_gbif(path):
    df = read_dwc_tsv(path, [
        'taxonID', 'acceptedNameUsageID', 'scientificName', 'scientificNameAuthorship',
        'canonicalName', 'taxonRank', 'taxonomicStatus',
        'kingdom', 'phylum', 'class', 'order', 'family', 'genus',
    ])
    out = pd.DataFrame({
        'namecode': df['taxonID'],
        'accepted_namecode': df['acceptedNameUsageID'],
        'scientific_name': df['scientificName'],
        'url_id': df['taxonID'],
        'accepted_url_id': df['acceptedNameUsageID'],
        'taxon_rank': df['taxonRank'],
        # 沒有 canonicalName 的用 scientificName 代替
        'simple_name': df['canonicalName'].fillna(df['scientificName']),
        'name_status': df['taxonomicStatus'],
        'author': df['scientificNameAuthorship'],
    })
    for r in HIGHER_RANKS:
        out[r] = df[r]
    return out


def build_col(path):
    df = read_dwc_tsv(path, [
        'dwc:taxonID', 'dwc:acceptedNameUsageID', 'dwc:scientificName',
        'dwc:taxonRank', 'dwc:scientificNameAuthorship', 'dwc:taxonomicStatus',
        'dwc:kingdom', 'dwc:phylum', 'dwc:class', 'dwc:order', 'dwc:family', 'dwc:genus',
    ])
    out = pd.DataFrame({
        'namecode': df['dwc:taxonID'],
        'accepted_namecode': df['dwc:acceptedNameUsageID'],
        'scientific_name': df['dwc:scientificName'],
        'url_id': df['dwc:taxonID'],
        'accepted_url_id': df['dwc:acceptedNameUsageID'],
        'taxon_rank': df['dwc:taxonRank'],
        'simple_name': [strip_author(n, a) for n, a in
                        zip(df['dwc:scientificName'], df['dwc:scientificNameAuthorship'])],
        'name_status': df['dwc:taxonomicStatus'],
        'author': df['dwc:scientificNameAuthorship'],
    })
    for r in HIGHER_RANKS:
        out[r] = df[f'dwc:{r}']
    return out


def build_tbn(path):
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[''])
    df = df.replace({np.nan: None})
    print(f'讀入 {len(df)} 筆')

    # 種下階層：infraspecies 依有值的欄位改成 subspecies / variety / form / cultigen
    def infra_rank(row):
        if row['taxonRank'] != 'infraspecies':
            return row['taxonRank']
        ranks = [r for r in ('subspecies', 'variety', 'form', 'cultigen') if row[r]]
        return ','.join(ranks) if ranks else row['taxonRank']

    # 命名者：取最下層的那一個（型 > 變種 > 亞種 > authorship）
    def author(row):
        for r in ('form', 'variety', 'subspecies'):
            if row[r]:
                return row[f'{r}Authorship']
        return row['authorship']

    var_df = pd.read_csv('variants.csv')
    char_map = dict(zip(var_df.B, var_df.A))

    def replace_char(s):
        if not s:
            return s
        for old, new in char_map.items():
            s = s.replace(old, new)
        return s

    def chinese_alternatives(alt_names, common_name):
        """alternativeName 以 ; 分隔，只留中文、轉換異體字、去掉和主要中文名相同的"""
        if not alt_names:
            return None
        main = replace_char(common_name)
        names = {replace_char(n.strip()) for n in alt_names.split(';')
                 if n.strip() and re.search(r'[一-鿿]', n)}
        names.discard(main)
        return ','.join(sorted(names)) or None

    out = pd.DataFrame({
        'namecode': df['taxonUUID'],
        'accepted_namecode': df['taxonUUID'],
        'scientific_name': df['scientificName'],
        'url_id': df['taxonUUID'],
        'accepted_url_id': df['taxonUUID'],
        'common_name_c': df['vernacularName'],
        'taxon_rank': df.apply(infra_rank, axis=1),
        'simple_name': df['simplifiedScientificName'],
        'name_status': 'accepted',
        'alternative_name_c': [chinese_alternatives(a, c) for a, c in
                               zip(df['alternativeName'], df['vernacularName'])],
        'author': df.apply(author, axis=1),
    })
    for r in HIGHER_RANKS:
        out[r] = df[r]
    return out


WORMS_PREFIX = 'urn:lsid:marinespecies.org:taxname:'


def build_worms(path):
    df = read_dwc_tsv(path, [
        'dwc:taxonID', 'dwc:parentNameUsageID', 'dwc:acceptedNameUsageID',
        'dwc:taxonomicStatus', 'dwc:taxonRank', 'dwc:scientificName',
        'dwc:scientificNameAuthorship',
    ])

    def aphia_id(v):
        return v.replace(WORMS_PREFIX, '') if v else None

    ids = [aphia_id(v) for v in df['dwc:taxonID']]
    parents = [aphia_id(v) for v in df['dwc:parentNameUsageID']]
    accepted = [aphia_id(v) for v in df['dwc:acceptedNameUsageID']]
    names = list(df['dwc:scientificName'])
    # WoRMS 的階層可能寫成 "Phylum (Division)"，只取第一個字
    ranks = [(r or '').split(' ')[0].lower() for r in df['dwc:taxonRank']]

    idx = {tid: i for i, tid in enumerate(ids)}

    # WoRMS 的 Taxon.tsv 沒有高階分類欄位，沿 parentNameUsageID 往上組出來
    # memo[i] = 這筆（含自己）往上的 {rank: name}
    memo = {}

    def classification(i):
        chain = []
        seen = set()
        cur = i
        while cur is not None and cur not in memo and cur not in seen:
            seen.add(cur)
            chain.append(cur)
            p = parents[cur]
            if p is None and accepted[cur]:  # 異名沒有 parent 的話，用有效名的分類
                p = accepted[cur]
            cur = idx.get(p) if p else None
        base = dict(memo[cur]) if cur is not None and cur in memo else {}
        for j in reversed(chain):
            cls = dict(base)
            if ranks[j] in HIGHER_RANKS:
                cls[ranks[j]] = names[j]
            memo[j] = cls
            base = cls
        return memo[i]

    cls_rows = [classification(i) for i in range(len(ids))]

    out = pd.DataFrame({
        'namecode': ids,
        'accepted_namecode': accepted,
        'scientific_name': [join_name_author(n, a) for n, a in
                            zip(names, df['dwc:scientificNameAuthorship'])],
        'url_id': ids,
        'accepted_url_id': accepted,
        'taxon_rank': df['dwc:taxonRank'],
        'simple_name': names,
        'name_status': df['dwc:taxonomicStatus'],
        'author': df['dwc:scientificNameAuthorship'],
    })
    for r in HIGHER_RANKS:
        out[r] = [c.get(r) for c in cls_rows]
    return out


BUILDERS = {'gbif': build_gbif, 'col': build_col, 'tbn': build_tbn, 'worms': build_worms}


def default_citation(source, version_date):
    if source == 'gbif':
        return ('GBIF Secretariat (2023). GBIF Backbone Taxonomy. Checklist dataset '
                f'https://doi.org/10.15468/39omei accessed via GBIF.org on {version_date}.')
    if source == 'tbn':
        year = version_date.split('-')[0]
        return (f'TBN：台灣生物多樣性網絡（{year}）TBN首頁 https://www.tbn.org.tw/ 。'
                f'瀏覽於 {version_date}。行政院農業委員會特有生物研究保育中心。')
    return None


def main():
    parser = argparse.ArgumentParser(description='產生 NomenMatch backbone 匯入檔')
    parser.add_argument('--source', '-s', required=True, choices=sorted(BUILDERS))
    parser.add_argument('--input', '-i', required=True, help='來源檔案路徑')
    parser.add_argument('--date', '-d', required=True, help='來源版本日期 (YYYY-MM-DD)')
    parser.add_argument('--citation', '-c', default=None,
                        help='引用文字（col、worms 必填；gbif、tbn 不給就用預設格式）')
    args = parser.parse_args()

    citation = args.citation or default_citation(args.source, args.date)
    if not citation:
        parser.error(f'{args.source} 必須用 -c 提供引用文字')

    out = BUILDERS[args.source](args.input)

    for c in OUTPUT_COLUMNS:
        if c not in out.columns:
            out[c] = None
    out = out[OUTPUT_COLUMNS].replace({np.nan: None})

    # 清理文字欄位：來源資料偶有 HTML 標籤（例 TBN 的 <i>Acrodictys</i>）、欄位內的 tab 或換行，
    # 會讓學名比對失準，也會讓匯入檔一筆資料跨多行
    for c in OUTPUT_COLUMNS:
        col = out[c]
        mask = col.notna()
        if not mask.any():
            continue
        cleaned = (col[mask].astype(str)
                   .str.replace(r'<[^>]+>', '', regex=True)
                   .str.replace(r'\s+', ' ', regex=True)
                   .str.strip())
        n_changed = int((cleaned != col[mask].astype(str)).sum())
        if n_changed:
            print(f'清理 {c}：{n_changed} 筆')
        out.loc[mask, c] = cleaned.replace('', None)

    print(f'有命名者 {out["author"].notna().sum()} / {len(out)} 筆')

    today_str = date.today().strftime('%Y%m%d')
    output_csv = f'./v2/source-data/source_{args.source}_{today_str}.csv'
    out.to_csv(output_csv, sep='\t', header=None, index=False)
    print(f'已輸出 {output_csv}')

    name, url_base, url = SOURCE_META[args.source]
    with open(output_csv + '.source', 'w', encoding='utf-8') as f:
        f.write('\t'.join([args.source, name, url_base, citation, url, args.date]) + '\n')
    print(f'已輸出 {output_csv}.source（切換時寫進 sources.csv）')


if __name__ == '__main__':
    main()
