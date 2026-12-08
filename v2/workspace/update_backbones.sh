#!/usr/bin/env bash
# 依序更新多個 backbone：每個來源 import → 檢查筆數 → activate → 刪匯入檔，全部自動。
# 任何一個來源檢查不過或出錯：rollback 這批（舊資料不受影響）並停止，後面的來源不做。
#
# 在主機 repo 根目錄執行（背景跑，跑完或失敗會通知）：
#   docker compose -f production.yml exec -d -u 0 \
#     -e NOTIFY_WEBHOOK='https://hooks.slack.com/services/...' \
#     php bash -c '/code/v2/workspace/update_backbones.sh \
#       ../source-data/source_worms_20261208.csv \
#       ../source-data/source_tbn_20261208.csv \
#       ../source-data/source_col_20261208.csv \
#       ../source-data/source_gbif_20261208.csv \
#       > /code/output_backbones.log 2>&1'
#
# 進度：cat v2/source-data/backbone_update_status.txt（一行目前狀態），詳細看 output_backbones.log
# NOTIFY_WEBHOOK 選用：Slack 相容的 incoming webhook，每個來源完成、失敗、全部完成時通知
#
# 檢查規則（可用環境變數調整）：
#   新批次筆數 >= 匯入檔行數 × MIN_FILE_RATIO（預設 0.98；匯入程式會略過少數無法解析的名稱）
#   有舊資料時，新批次筆數 >= 舊資料筆數 × MIN_OLD_RATIO（預設 0.8；防止來源檔不完整卻把舊資料刪掉）
#   匯入前可用空間 >= 匯入檔大小 × DISK_FACTOR（預設 4；新資料＋切換時合併 segment 的暫存）

set -uo pipefail

cd "$(dirname "$0")"
EP=$(tr -d ' \r\n' < ../conf/solr_endpoint)
EP=${EP%/}
STATUS=../source-data/backbone_update_status.txt
MIN_FILE_RATIO=${MIN_FILE_RATIO:-0.98}
MIN_OLD_RATIO=${MIN_OLD_RATIO:-0.8}
DISK_FACTOR=${DISK_FACTOR:-4}

log() { echo "[$(date '+%F %T')] $*"; }

status() { echo "[$(date '+%F %T')] $*" > "$STATUS"; log "$*"; }

notify() {
	[ -n "${NOTIFY_WEBHOOK:-}" ] || return 0
	local msg=${1//\"/\\\"}
	curl -sS -X POST -H 'Content-Type: application/json' \
		--data "{\"text\": \"[NomenMatch backbone] $msg\"}" "$NOTIFY_WEBHOOK" > /dev/null || true
}

fail() {
	status "失敗：$*"
	notify "失敗：$*"
	exit 1
}

solr_count() {
	curl -sS -G "$EP/select" --data-urlencode "q=$1" --data-urlencode rows=0 --data-urlencode wt=json \
		| grep -o '"numFound":[0-9]*' | cut -d: -f2
}

[ $# -gt 0 ] || { sed -n '2,20p' "$0"; exit 1; }

# 先檢查所有檔案都在，避免跑到一半才發現少檔
for csv in "$@"; do
	[ -f "$csv" ] && [ -f "$csv.source" ] || fail "找不到 $csv 或 $csv.source"
done

done_list=()
for csv in "$@"; do
	batch=$(basename "$csv" .csv); batch=${batch#source_}
	source=${batch%_*}

	# 磁碟空間
	need_kb=$(( $(du -k "$csv" | cut -f1) * DISK_FACTOR ))
	avail_kb=$(df -k --output=avail . | tail -1 | tr -d ' ')
	[ "$avail_kb" -ge "$need_kb" ] || \
		fail "$source 空間不足：可用 $((avail_kb/1024))MB，需要約 $((need_kb/1024))MB（已完成：${done_list[*]:-無}）"

	n_old=$(solr_count "source:$source AND -batch:$batch")
	n_file=$(wc -l < "$csv")

	status "$source 匯入中（$n_file 行，舊資料 $n_old 筆）"
	if ! bash ./source_batch.sh import "$csv"; then
		bash ./source_batch.sh rollback "$batch"
		fail "$source 匯入出錯，已 rollback，舊資料不受影響（已完成：${done_list[*]:-無}）"
	fi

	n_new=$(solr_count "batch:$batch")
	log "$source 檢查：新 $n_new 筆／檔案 $n_file 行／舊 $n_old 筆"
	ok=$(awk -v n="$n_new" -v f="$n_file" -v o="$n_old" -v rf="$MIN_FILE_RATIO" -v ro="$MIN_OLD_RATIO" \
		'BEGIN { print (n >= f*rf && (o == 0 || n >= o*ro)) ? 1 : 0 }')
	if [ "$ok" != 1 ]; then
		bash ./source_batch.sh rollback "$batch"
		fail "$source 筆數檢查不過（新 $n_new／檔案 $n_file／舊 $n_old），已 rollback（已完成：${done_list[*]:-無}）"
	fi

	status "$source 切換中"
	bash ./source_batch.sh activate "$batch" || fail "$source activate 出錯，請手動檢查（source_batch.sh status）"

	rm -f "$csv"
	done_list+=("$source")
	notify "$source 完成：$n_old → $n_new 筆"
done

status "全部完成：${done_list[*]}"
notify "全部完成：${done_list[*]}"
