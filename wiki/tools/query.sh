#!/usr/bin/env bash
# 問い 1 つを claude に渡し、言い換え語の Grep・人のページの全文読み・index.md の順で根拠を探させ、
# 根拠引用付きの pages/synthesis/<日付>_<slug>.md を apply.py で書く。
# --print は synthesis も log.md も書かず、答えだけを標準出力に出す(既定 sonnet)。
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MODEL=
PRINT=
SLUG=
Q=
usage() { echo 'usage: query.sh "<問い>" [--print] [--root DIR] [--model opus] [--slug <英小文字ハイフン>]' >&2; exit 2; }
while [ $# -gt 0 ]; do
  case "$1" in
    --root) ROOT=$(cd "$2" && pwd); shift 2 ;;
    --model) MODEL=$2; shift 2 ;;
    --slug) SLUG=$2; shift 2 ;;
    --print) PRINT=1; shift ;;
    -*) usage ;;
    *) [ -z "$Q" ] || usage; Q=$1; shift ;;
  esac
done
[ -n "$Q" ] || usage
[ -n "$MODEL" ] || MODEL=${PRINT:+sonnet}; MODEL=${MODEL:-opus}

TMP=${TMPDIR:-${CLAUDE_JOB_DIR:+$CLAUDE_JOB_DIR/tmp}}
TMP=${TMP:-/tmp}
mkdir -p "$TMP"
prompt=$(mktemp "$TMP/query.XXXXXX"); out=$(mktemp "$TMP/query.XXXXXX"); err=$(mktemp "$TMP/query.XXXXXX")
trap 'rm -f "$prompt" "$out" "$err"' EXIT

stamp() { TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M'; }

{
  cat "$ROOT/tools/prompts/query.md"
  printf '\n--- index.md ---\n'; cat "$ROOT/index.md"
  printf '\n--- 問い ---\n%s\n' "$Q"
  [ -z "$SLUG" ] || printf 'slug: %s\n' "$SLUG"
  printf '今日: %s\n' "$(stamp)"
  if [ -n "$PRINT" ]; then echo 'モード: print'; else echo 'モード: page'; fi
} > "$prompt"

SECONDS=0; rc=0
# ARG_MAX を避けて stdin で渡す。cwd を ROOT にするのは ROOT/CLAUDE.md と pages/ を読ませるため。
(cd "$ROOT" && claude -p --model "$MODEL" --tools "Read,Grep,Glob" < "$prompt") > "$out" 2> "$err" || rc=$?
echo "query: claude=${SECONDS}s rc=$rc" >&2
if [ "$rc" -ne 0 ]; then
  sed -n '1,3p' "$err" "$out" >&2
  if grep -qiE 'rate limit|usage limit|too many requests' "$out" "$err"; then
    [ -n "$PRINT" ] || printf '## [%s] query | RATE_LIMIT | 0\n' "$(stamp)" >> "$ROOT/log.md"
    exit 75
  fi
  [ -n "$PRINT" ] && exit 1
  printf '## [%s] query | error rc=%s | %s\n' "$(stamp)" "$rc" \
    "$(sed -n '1,3p' "$err" "$out" | tr '\n|' '  ' | cut -c1-300 | iconv -c -f UTF-8 -t UTF-8)" >> "$ROOT/log.md"
  exit 1
fi

if [ -n "$PRINT" ]; then cat "$out"; exit 0; fi

if ! python3 "$ROOT/tools/apply.py" --root "$ROOT" < "$out"; then
  mkdir -p "$ROOT/tools/state"
  keep="$ROOT/tools/state/query_failed_$(date '+%Y%m%d_%H%M%S').txt"
  cp "$out" "$keep"
  echo "query: apply failed -> $keep" >&2
  exit 1
fi

python3 "$ROOT/tools/index.py" --root "$ROOT" >/dev/null
sed -n 's|^=== FILE \(pages/synthesis/.*\) ===$|\1|p' "$out" | head -1
