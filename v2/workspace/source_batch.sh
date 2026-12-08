#!/usr/bin/env bash
# backbone 整批更新（不清空舊資料、匯完再切換）
#
# 在 php 容器內執行（repo 根目錄、主機上）：
#   docker compose -f production.yml exec -u 0 php bash /code/v2/workspace/source_batch.sh <指令> ...
#
# 指令：
#   import   <source_xxx_YYYYMMDD.csv>  匯入新批次（查詢時先排除），batch 名稱取自檔名，例 gbif_20261208
#   status                              各 source / batch 的筆數，以及目前未啟用的 batch
#   activate <batch>                    啟用新批次：寫入 sources.csv → 開放查詢 → 刪掉同 source 的舊資料
#   rollback <batch>                    放棄新批次：刪掉這個 batch，舊資料不受影響
#
# 流程：import → status 確認筆數 → （選用）直接查 Solr 抽查新資料：
#   curl 'http://127.0.0.1:8983/solr/taxa/select?q=simple_name:"Passer montanus"&fq=batch:gbif_20261208'
#   → activate；有問題就 rollback
# 同一時間只做一個 source；新舊兩份資料會同時佔用磁碟，activate 後會 expungeDeletes 收回空間。

set -euo pipefail

cd "$(dirname "$0")"
EP=$(tr -d ' \r\n' < ../conf/solr_endpoint)
EP=${EP%/}
DATA_DIR=../source-data
INACTIVE=$DATA_DIR/inactive_batches.txt
SOURCES=$DATA_DIR/sources.csv

touch "$INACTIVE"

solr_count() {  # solr_count <query>
	curl -sS -G "$EP/select" --data-urlencode "q=$1" --data-urlencode rows=0 --data-urlencode wt=json \
		| grep -o '"numFound":[0-9]*' | cut -d: -f2
}

solr_delete() {  # solr_delete <query>
	curl -sS "$EP/update?commit=true" -H 'Content-Type: text/xml' \
		--data-binary "<delete><query>$1</query></delete>" > /dev/null
}

check_batch_name() {
	[[ "$1" =~ ^[a-z0-9]+_[0-9]{8}$ ]] || { echo "batch 名稱格式錯誤：$1（例 gbif_20261208）" >&2; exit 1; }
}

cmd=${1:-}
case "$cmd" in
import)
	csv=${2:?請給匯入檔路徑，例 ../source-data/source_gbif_20261208.csv}
	base=$(basename "$csv" .csv)          # source_gbif_20261208
	batch=${base#source_}                  # gbif_20261208
	check_batch_name "$batch"
	source=${batch%_*}                     # gbif
	[ -f "$csv.source" ] || { echo "找不到 $csv.source（請和 csv 一起上傳）" >&2; exit 1; }

	# Solr 必須已經有 author、batch 欄位（Schema API 加），否則會被自動建成錯誤的型別
	for field in author batch; do
		curl -sf "$EP/schema/fields/$field" > /dev/null || \
			{ echo "Solr 沒有 $field 欄位，請先用 Schema API 新增" >&2; exit 1; }
	done

	if [ "$(solr_count "batch:$batch")" != "0" ]; then
		echo "batch $batch 已經有資料，請先 rollback $batch 再重新匯入" >&2; exit 1
	fi

	grep -qx "$batch" "$INACTIVE" || echo "$batch" >> "$INACTIVE"
	echo "[$(date '+%F %T')] 匯入 $csv → source=$source batch=$batch（查詢時暫不顯示）"
	php importChecklistToSolr.php "$csv" "$source" "$batch"
	echo "[$(date '+%F %T')] 匯入完成：batch $batch 共 $(solr_count "batch:$batch") 筆；檔案 $(wc -l < "$csv") 行"
	echo "確認筆數後執行：source_batch.sh activate $batch"
	;;

status)
	curl -sS -G "$EP/select" --data-urlencode 'q=*:*' --data-urlencode rows=0 --data-urlencode wt=json \
		--data-urlencode facet=true --data-urlencode facet.field=source --data-urlencode facet.field=batch \
		--data-urlencode facet.missing=true --data-urlencode facet.limit=-1 \
		| php -r '$j=json_decode(stream_get_contents(STDIN),true); foreach(["source","batch"] as $f){echo "== $f\n"; $a=$j["facet_counts"]["facet_fields"][$f]; for($i=0;$i<count($a);$i+=2){ if($a[$i+1]) echo "  ".($a[$i]??"(無 batch)")."\t".$a[$i+1]."\n"; }}'
	echo "== 未啟用的 batch"
	sed 's/^/  /' "$INACTIVE"
	;;

activate)
	batch=${2:?請給 batch，例 gbif_20261208}
	check_batch_name "$batch"
	source=${batch%_*}
	meta=$DATA_DIR/source_$batch.csv.source
	n_new=$(solr_count "batch:$batch")
	[ "$n_new" != "0" ] || { echo "batch $batch 沒有資料，不能啟用" >&2; exit 1; }
	[ -f "$meta" ] || { echo "找不到 $meta" >&2; exit 1; }
	n_old=$(solr_count "source:$source AND -batch:$batch")
	echo "啟用 $batch：新 $n_new 筆，將刪除舊資料 $n_old 筆"

	# 1. sources.csv：取代這個 source 的那一列（沒有就新增）
	cp "$SOURCES" "$SOURCES.bak"
	awk -F'\t' -v src="$source" -v meta="$meta" '
		BEGIN { getline line < meta }
		$1 == src { print line; done = 1; next }
		{ print }
		END { if (!done) print line }' "$SOURCES.bak" > "$SOURCES"

	# 2. 開放查詢（從未啟用清單移除）
	grep -vx "$batch" "$INACTIVE" > "$INACTIVE.tmp" || true
	mv "$INACTIVE.tmp" "$INACTIVE"

	# 3. 刪掉同 source 的舊資料（含沒有 batch 欄位的舊版資料），再收回磁碟空間
	solr_delete "source:$source AND -batch:$batch"
	curl -sS "$EP/update?commit=true&expungeDeletes=true" > /dev/null
	echo "[$(date '+%F %T')] 完成：source $source 現有 $(solr_count "source:$source") 筆"
	;;

rollback)
	batch=${2:?請給 batch，例 gbif_20261208}
	check_batch_name "$batch"
	solr_delete "batch:$batch"
	grep -vx "$batch" "$INACTIVE" > "$INACTIVE.tmp" || true
	mv "$INACTIVE.tmp" "$INACTIVE"
	echo "已刪除 batch $batch；舊資料不受影響"
	;;

*)
	sed -n '2,17p' "$0"
	exit 1
	;;
esac
