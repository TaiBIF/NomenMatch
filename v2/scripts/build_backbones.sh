#!/usr/bin/env bash
# 本機：依序產生 backbone 匯入檔 → 傳到主機 →（選用）在主機啟動 update_backbones.sh
#
# 使用方式（在 repo 根目錄執行）：
#   cp v2/scripts/backbones.conf.example backbones.conf   # 填好各來源的檔案路徑、日期、引用（不進 git）
#   bash v2/scripts/build_backbones.sh backbones.conf           # 只產生並上傳
#   bash v2/scripts/build_backbones.sh backbones.conf --start   # 上傳後直接在主機開始更新
#
# 順序固定 WoRMS → TBN → COL → GBIF；conf 裡 *_INPUT 留空的來源會略過。
# 任一步失敗就停止，不會上傳或啟動不完整的結果。

set -euo pipefail

conf=${1:?請給設定檔，例 backbones.conf}
start=${2:-}
# shellcheck source=/dev/null
source "$conf"

REMOTE=${REMOTE:-nm-new}
REMOTE_DIR=${REMOTE_DIR:-NomenMatch}
ORDER=(worms tbn col gbif)

[ -f v2/scripts/generate_source.py ] || { echo "請在 repo 根目錄執行" >&2; exit 1; }

files=()
for src in "${ORDER[@]}"; do
	up=$(echo "$src" | tr a-z A-Z)
	input_var=${up}_INPUT; date_var=${up}_DATE; cit_var=${up}_CITATION
	input=${!input_var:-}; vdate=${!date_var:-}; citation=${!cit_var:-}

	if [ -z "$input" ]; then
		echo "== ${src}：略過（沒有設定 ${input_var}）"
		continue
	fi
	[ -f "$input" ] || { echo "找不到 $input" >&2; exit 1; }
	[ -n "$vdate" ] || { echo "請設定 ${date_var}" >&2; exit 1; }

	echo "== ${src}：產生中（${input}）"
	args=(-s "$src" -i "$input" -d "$vdate")
	[ -n "$citation" ] && args+=(-c "$citation")
	python3 v2/scripts/generate_source.py "${args[@]}"

	# 產生的檔名用執行當天日期；GBIF 可能跑過午夜，所以直接取最新的那個
	csv=$(ls -t v2/source-data/source_"${src}"_*.csv | head -1)
	[ -f "$csv.source" ] || { echo "找不到 $csv.source" >&2; exit 1; }
	files+=("$csv")
done

[ ${#files[@]} -gt 0 ] || { echo "沒有要處理的來源" >&2; exit 1; }

echo "== 上傳到 $REMOTE:$REMOTE_DIR/v2/source-data/"
for csv in "${files[@]}"; do
	scp "$csv" "$csv.source" "$REMOTE:$REMOTE_DIR/v2/source-data/"
done

remote_args=""
for csv in "${files[@]}"; do
	remote_args+=" ../source-data/$(basename "$csv")"
done
run="/code/v2/workspace/update_backbones.sh$remote_args > /code/output_backbones.log 2>&1"
env_opt=""
[ -n "${NOTIFY_WEBHOOK:-}" ] && env_opt="-e NOTIFY_WEBHOOK='$NOTIFY_WEBHOOK'"
# 用 docker exec 而不是 docker compose exec：compose 需要 --env-file 才能解析 production.yml
remote_cmd="docker exec -d -u 0 $env_opt nomenmatch-php bash -c '$run'"

if [ "$start" = "--start" ]; then
	echo "== 在主機啟動更新"
	ssh "$REMOTE" "$remote_cmd"
	echo "已在背景開始。進度：ssh $REMOTE cat $REMOTE_DIR/v2/source-data/backbone_update_status.txt"
else
	echo "== 完成上傳。要開始更新，在主機執行（或加 --start 重跑這支）："
	echo "$remote_cmd"
fi

echo "本機產生的檔案可以刪掉：rm ${files[*]/%/*}"
