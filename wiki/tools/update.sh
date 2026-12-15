#!/usr/bin/env bash
# 増分の 1 コマンド: sync → 新規・変更のある raw を ingest(-P 4) → hubs → index → lint。
#   bash wiki/tools/update.sh --src <host-repo-path> [--root DIR] [--model opus]
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
SRC=
MODEL=opus
while [ $# -gt 0 ]; do
  case "$1" in
    --src) SRC=$2; shift 2 ;;
    --root) ROOT=$(cd "$2" && pwd); shift 2 ;;
    --model) MODEL=$2; shift 2 ;;
    *) echo "usage: update.sh --src <host-repo-path> [--root DIR] [--model opus]" >&2; exit 2 ;;
  esac
done
[ -n "$SRC" ] || { echo "usage: update.sh --src <host-repo-path> [--root DIR] [--model opus]" >&2; exit 2; }

echo "update: 1/4 sync"
python3 "$ROOT/tools/sync.py" --root "$ROOT" --src "$SRC"

echo "update: 2/4 ingest(新規・変更分、-P 4)"
todo=$(mktemp)
trap 'rm -f "$todo"' EXIT
awk -F'\t' 'NR>1{print $1"\t"$2}' "$ROOT/tools/state/raw_manifest.tsv" | while IFS=$'\t' read -r raw sha; do
  if ! grep -qF "ingest | $raw | sha=$sha" "$ROOT/log.md" 2>/dev/null; then
    printf '%s\n' "$raw"
  fi
done > "$todo"
n=$(wc -l < "$todo" | tr -d ' ')
echo "update: ingest 対象 $n 本"
if [ "$n" -gt 0 ]; then
  xargs -P 4 -I{} bash "$ROOT/tools/ingest.sh" --root "$ROOT" --model "$MODEL" {} < "$todo" \
    > /dev/null || true
fi

echo "update: 3/4 hubs"
python3 "$ROOT/tools/hubs.py" --root "$ROOT"

echo "update: 4/4 index + lint"
python3 "$ROOT/tools/index.py" --root "$ROOT"
python3 "$ROOT/tools/lint.py" --root "$ROOT" || true

fail_n=$(grep -cE '^## \[.*\] ingest \| error ' "$ROOT/log.md" 2>/dev/null || true)
rate_n=$(grep -c 'RATE_LIMIT' "$ROOT/log.md" 2>/dev/null || true)
echo "update: done(log.md 累計: 失敗 ${fail_n:-0} 件、RATE_LIMIT ${rate_n:-0} 件)"
