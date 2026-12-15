#!/usr/bin/env bash
# 語彙の種(tools/state/vocab.tsv)を作る。1 回、opus。
# 並列で ingest するとハブの表記(人物・概念・仮説の名前)が揺れるので、先に語彙を決める。
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MODEL=opus
while [ $# -gt 0 ]; do
  case "$1" in
    --root) ROOT=$(cd "$2" && pwd); shift 2 ;;
    --model) MODEL=$2; shift 2 ;;
    *) echo "usage: seed.sh [--root DIR] [--model opus]" >&2; exit 2 ;;
  esac
done

MATERIALS=(
  raw/repo/product-roadmap.md
  raw/repo/technical-moat-thesis.md
  raw/dl/README.md
  raw/dl/DESIGN.md
  raw/eg/README.md
)
for m in "${MATERIALS[@]}"; do
  [ -e "$ROOT/$m" ] || { echo "seed: 材料が無い: $m" >&2; exit 1; }
done

stamp() { TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M'; }

TMP=${TMPDIR:-${CLAUDE_JOB_DIR:+$CLAUDE_JOB_DIR/tmp}}
TMP=${TMP:-/tmp}
mkdir -p "$TMP"
prompt=$(mktemp "$TMP/seed.XXXXXX"); out=$(mktemp "$TMP/seed.XXXXXX"); err=$(mktemp "$TMP/seed.XXXXXX")
trap 'rm -f "$prompt" "$out" "$err"' EXIT

{
  cat "$ROOT/tools/prompts/seed.md"
  printf '\n--- 材料(Read で読むこと) ---\n'
  for m in "${MATERIALS[@]}"; do printf '%s\n' "$m"; done
  printf '\n今日: %s\n' "$(stamp)"
} > "$prompt"

SECONDS=0; rc=0
# ARG_MAX を避けて stdin で渡す。cwd を ROOT にするのは ROOT/CLAUDE.md と raw/ を読ませるため。
(cd "$ROOT" && claude -p --model "$MODEL" --tools "Read,Grep,Glob" < "$prompt") > "$out" 2> "$err" || rc=$?
echo "seed: claude=${SECONDS}s rc=$rc" >&2
if [ "$rc" -ne 0 ]; then
  sed -n '1,5p' "$err" "$out" >&2
  if grep -qiE 'rate limit|usage limit|too many requests' "$out" "$err"; then
    printf '## [%s] seed | RATE_LIMIT | 0\n' "$(stamp)" >> "$ROOT/log.md"
    exit 75
  fi
  printf '## [%s] seed | error rc=%s | %s\n' "$(stamp)" "$rc" \
    "$(sed -n '1,3p' "$err" "$out" | tr '\n|' '  ' | cut -c1-300 | iconv -c -f UTF-8 -t UTF-8)" >> "$ROOT/log.md"
  exit 1
fi

if ! python3 "$ROOT/tools/apply.py" --root "$ROOT" < "$out"; then
  mkdir -p "$ROOT/tools/state"
  keep="$ROOT/tools/state/seed_failed_$(date '+%Y%m%d_%H%M%S').txt"
  cp "$out" "$keep"; echo "seed: apply failed -> $keep" >&2; exit 1
fi
grep -qF "## [" "$ROOT/log.md" 2>/dev/null && \
  grep -qF " seed | " "$ROOT/log.md" || \
  printf '## [%s] seed | vocab.tsv | %s lines\n' "$(stamp)" "$(wc -l < "$ROOT/tools/state/vocab.tsv" | tr -d ' ')" >> "$ROOT/log.md"
echo "seed: done ($(wc -l < "$ROOT/tools/state/vocab.tsv" | tr -d ' ') lines)"
