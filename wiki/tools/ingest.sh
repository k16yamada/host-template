#!/usr/bin/env bash
# raw 1 本を pages/notes/ のノート 1 本にする(1 raw = 1 ノート)。opus、道具無し。
# 冪等性の判定は log.md の同じ sha の行。同じ raw で sha が違えば作り直す(created は保つ)。
# --force は sha が同じでも作り直す(manifest の origin だけ変わったとき等。created は保つ)。
# 並列は -P 3 まで(レート制限と負荷を抑えるため上げすぎない):
#   ls wiki/raw/reference/interviews/*.md | xargs -P 3 -I{} bash tools/ingest.sh {}
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MODEL=opus
RAW=
FORCE=
USAGE="usage: ingest.sh <raw のパス> [--root DIR] [--model opus] [--force]"
while [ $# -gt 0 ]; do
  case "$1" in
    --root) ROOT=$(cd "$2" && pwd); shift 2 ;;
    --model) MODEL=$2; shift 2 ;;
    --force) FORCE=1; shift ;;
    -*) echo "$USAGE" >&2; exit 2 ;;
    *) RAW=$1; shift ;;
  esac
done
RAW=${RAW#"$ROOT"/}   # 絶対パスで渡されても root 相対に直す(xargs から呼べるように)
[ -n "$RAW" ] && [ -e "$ROOT/$RAW" ] || { echo "$USAGE" >&2; exit 2; }
case "$RAW" in
  raw/*) : ;;
  *) echo "ingest: raw/ 配下のパスを渡すこと: $RAW" >&2; exit 2 ;;
esac

stamp() { TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M'; }
# sha256 の先頭 12 桁(GNU coreutils は sha256sum、macOS 旧版は shasum。値は同じ)
sha12() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi | cut -c1-12; }

sha=$(sha12 "$ROOT/$RAW")
logline="ingest | $RAW | sha=$sha"
if [ -z "$FORCE" ] && [ -e "$ROOT/log.md" ] && grep -qF "$logline" "$ROOT/log.md"; then
  echo "ingest: skip $RAW(済み)"; exit 0
fi

# manifest から origin / kind / date を引く
manifest_line=$(awk -F'\t' -v r="$RAW" '$1==r{print; exit}' "$ROOT/tools/state/raw_manifest.tsv" 2>/dev/null || true)
if [ -z "$manifest_line" ]; then
  echo "ingest: $RAW が raw_manifest.tsv に無い。先に tools/sync.py" >&2; exit 2
fi

# 出力ファイル名: manifest で basename が一意なら basename、重複するなら <親ディレクトリ名>--<basename>、
# それでも重複するならさらに上の階層を前置する。既存ファイルを見ずに manifest だけで決めるので、
# 並列 ingest でも同名の raw が同じノートに書かれない(NFC 前提)。
out_name=$(python3 -c '
import sys
rows = [l.split("\t")[0].split("/") for l in open(sys.argv[1], encoding="utf-8") if l.strip() and not l.startswith("#")]
me = sys.argv[2].split("/")
same = [r for r in rows if r[-1] == me[-1]]
for k in range(1, len(me)):
    name = "--".join(me[-k:])
    if sum("--".join(r[-k:]) == name for r in same) <= 1:
        break
print(name)
' "$ROOT/tools/state/raw_manifest.tsv" "$RAW")
created=$(sed -n '1,/^created:/s/^created: *//p' "$ROOT/pages/notes/$out_name" 2>/dev/null | head -1 || true)
origin=$(printf '%s' "$manifest_line" | cut -f3)
kind=$(printf '%s' "$manifest_line" | cut -f4)
date=$(printf '%s' "$manifest_line" | cut -f5)

TMP=${TMPDIR:-${CLAUDE_JOB_DIR:+$CLAUDE_JOB_DIR/tmp}}
TMP=${TMP:-/tmp}
mkdir -p "$TMP"
prompt=$(mktemp "$TMP/ingest.XXXXXX"); out=$(mktemp "$TMP/ingest.XXXXXX"); err=$(mktemp "$TMP/ingest.XXXXXX")
trap 'rm -f "$prompt" "$out" "$err"' EXIT

{
  cat "$ROOT/tools/prompts/source.md"
  printf '\n--- vocab.tsv ---\n'; cat "$ROOT/tools/state/vocab.tsv" 2>/dev/null || printf '(無い。先に tools/seed.sh)\n'
  printf '\n--- manifest の行(raw_path sha12 origin kind date src_path aliases dropped_lines conv src_sha12) ---\n%s\n' "$manifest_line"
  printf '\n--- raw %s ---\n' "$RAW"
  head -c 150000 "$ROOT/$RAW"
  if [ "$(wc -c < "$ROOT/$RAW")" -gt 150000 ]; then printf '\n(先頭 150000 字で切った)\n'; fi
  printf '\n出力ファイル名: pages/notes/%s\n' "$out_name"
  printf 'origin: %s\nkind: %s\ndate: %s\n' "$origin" "$kind" "$date"
  printf '今日: %s\n' "$(stamp)"
  printf 'log.md への追記行(この 1 行をそのまま出力): ## [%s] %s\n' "$(stamp)" "$logline"
} > "$prompt"

SECONDS=0; rc=0
# ARG_MAX を避けて stdin で渡す。cwd を ROOT にするのは ROOT/CLAUDE.md を読ませるため。
(cd "$ROOT" && claude -p --model "$MODEL" --tools "" < "$prompt") > "$out" 2> "$err" || rc=$?
echo "ingest: $RAW claude=${SECONDS}s rc=$rc" >&2
if [ "$rc" -ne 0 ]; then
  sed -n '1,3p' "$err" "$out" >&2
  if grep -qiE 'rate limit|usage limit|too many requests' "$out" "$err"; then
    printf '## [%s] ingest | RATE_LIMIT %s | 0\n' "$(stamp)" "$RAW" >> "$ROOT/log.md"
    exit 75
  fi
  printf '## [%s] ingest | error %s rc=%s | %s\n' "$(stamp)" "$RAW" "$rc" \
    "$(sed -n '1,3p' "$err" "$out" | tr '\n|' '  ' | cut -c1-300 | iconv -c -f UTF-8 -t UTF-8)" >> "$ROOT/log.md"
  exit 1
fi

if ! python3 "$ROOT/tools/apply.py" --root "$ROOT" < "$out"; then
  mkdir -p "$ROOT/tools/state"
  keep="$ROOT/tools/state/ingest_failed_$(basename "$RAW" .md)_$(date '+%Y%m%d_%H%M%S').txt"
  cp "$out" "$keep"; echo "ingest: apply failed -> $keep" >&2; exit 1
fi
# 作り直しでも created は最初の ingest の日付を保つ
# sed -i は GNU と BSD で引数が違うので、バックアップの拡張子を付けて書き、消す
[ -n "$created" ] && sed -i.bak "1,/^created:/s/^created: .*/created: $created/" "$ROOT/pages/notes/$out_name" \
  && rm -f "$ROOT/pages/notes/$out_name.bak"
# log 行は冪等性の根拠。LLM が書き損ねても skip が効くように bash 側で補う。
grep -qF "$logline" "$ROOT/log.md" || printf '## [%s] %s\n' "$(stamp)" "$logline" >> "$ROOT/log.md"

# このノートがリンクしたハブを出力する(今は使っていない)(prompts/source.md は
# 常に .md 付きの表記でリンクさせる)
grep -oE '\[\[pages/(entities|concepts|projects|experiments)/[^]|#]+\.md' \
  "$ROOT/pages/notes/$out_name" 2>/dev/null | sed 's/^\[\[//' | sort -u

echo "ingest: done $RAW -> pages/notes/$out_name"
