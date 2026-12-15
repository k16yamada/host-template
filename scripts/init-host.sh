#!/usr/bin/env bash
# host-template のモジュラー初期化スクリプト
#
# 使い方（対話モード）:
#   bash scripts/init-host.sh
#
# 使い方（非対話・フラグ指定）:
#   bash scripts/init-host.sh \
#     --name acme-host \
#     --with-wiki --with-hooks --with-design --with-docs-jp \
#     --repos "acme-design,acme-web,acme-api" \
#     --design-repos "acme-design,acme-web" \
#     [--vault-path /home/kyamada/code/kyamada-vault] \
#     [--skip-install]
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
HOST_NAME=""
WITH_WIKI=""
WITH_HOOKS=""
WITH_DESIGN=""
WITH_DOCS_JP=""
REPOS_CSV=""
DESIGN_REPOS_CSV=""
VAULT_PATH="/home/kyamada/code/kyamada-vault"
SKIP_INSTALL=0
NON_INTERACTIVE=0

usage() {
  cat <<'EOF'
Usage: bash scripts/init-host.sh [options]
  --name <host-name>          ホスト名（省略時は現在のディレクトリ名）
  --with-wiki | --no-wiki     LLM wiki (wiki/) を残す / 削除する
  --with-hooks | --no-hooks   保護フック (tools/hooks/ + .agents/hooks.json) を残す / 削除する
  --with-design | --no-design デザイン 2 段階目視ゲート有効化 + デザイン系スキル導入
  --with-docs-jp | --no-docs-jp 日本語文書スキル (coji/natural-japanese) を導入
  --repos "a,b,c"             直下に並べる子リポジトリ名（カンマ区切り）
  --design-repos "a,b"        デザインゲート対象の子リポジトリ名（カンマ区切り）
  --vault-path <path>         個人 vault パス（既定: /home/kyamada/code/kyamada-vault）
  --skip-install              npx skills add による追加スキル取得をスキップ
  -h, --help                  このヘルプを表示
EOF
}

while [ $# -gt 0 ]; do
  NON_INTERACTIVE=1
  case "$1" in
    --name) HOST_NAME=$2; shift 2 ;;
    --with-wiki) WITH_WIKI=1; shift ;;
    --no-wiki) WITH_WIKI=0; shift ;;
    --with-hooks) WITH_HOOKS=1; shift ;;
    --no-hooks) WITH_HOOKS=0; shift ;;
    --with-design) WITH_DESIGN=1; shift ;;
    --no-design) WITH_DESIGN=0; shift ;;
    --with-docs-jp) WITH_DOCS_JP=1; shift ;;
    --no-docs-jp) WITH_DOCS_JP=0; shift ;;
    --repos) REPOS_CSV=$2; shift 2 ;;
    --design-repos) DESIGN_REPOS_CSV=$2; shift 2 ;;
    --vault-path) VAULT_PATH=$2; shift 2 ;;
    --skip-install) SKIP_INSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

ask_yn() {
  local prompt=$1 default=$2 ans
  read -r -p "$prompt [$default]: " ans
  ans=${ans:-$default}
  case "$ans" in
    y|Y|yes|YES) echo 1 ;;
    *) echo 0 ;;
  esac
}

DEFAULT_NAME=$(basename "$ROOT")
if [ "$NON_INTERACTIVE" -eq 0 ]; then
  read -r -p "ホスト名 [$DEFAULT_NAME]: " HOST_NAME
  HOST_NAME=${HOST_NAME:-$DEFAULT_NAME}
  WITH_WIKI=$(ask_yn "LLM wiki (wiki/) を有効にしますか?" "Y")
  WITH_HOOKS=$(ask_yn "保護フック (harness_guard.py) を有効にしますか?" "Y")
  WITH_DESIGN=$(ask_yn "デザインレビューゲート＋デザイン系スキルを導入しますか?" "n")
  WITH_DOCS_JP=$(ask_yn "日本語文書スキル (coji/natural-japanese) を導入しますか?" "n")
  read -r -p "直下に並べる子リポジトリ名（カンマ区切り、無ければ空）: " REPOS_CSV
  if [ "$WITH_DESIGN" -eq 1 ]; then
    read -r -p "デザインゲート対象の子リポジトリ名（カンマ区切り、無ければ空）: " DESIGN_REPOS_CSV
  fi
fi

HOST_NAME=${HOST_NAME:-$DEFAULT_NAME}
WITH_WIKI=${WITH_WIKI:-1}
WITH_HOOKS=${WITH_HOOKS:-1}
WITH_DESIGN=${WITH_DESIGN:-0}
WITH_DOCS_JP=${WITH_DOCS_JP:-0}

echo "==> Initializing host: $HOST_NAME (wiki=$WITH_WIKI, hooks=$WITH_HOOKS, design=$WITH_DESIGN, docs_jp=$WITH_DOCS_JP)"

python3 - "$ROOT" "$HOST_NAME" "$WITH_WIKI" "$WITH_HOOKS" "$WITH_DESIGN" "$REPOS_CSV" "$DESIGN_REPOS_CSV" "$VAULT_PATH" <<'PY'
import json, re, shutil, sys
from pathlib import Path

root = Path(sys.argv[1])
host_name = sys.argv[2]
with_wiki = sys.argv[3] == "1"
with_hooks = sys.argv[4] == "1"
with_design = sys.argv[5] == "1"
repos = [x.strip().strip("/") for x in sys.argv[6].split(",") if x.strip().strip("/")]
design_repos = [x.strip().strip("/") for x in sys.argv[7].split(",") if x.strip().strip("/")]
vault_path = sys.argv[8]

def process_module_blocks(text: str, name: str, enabled: bool) -> str:
    start = f"<!-- MODULE:{name}:START -->"
    end = f"<!-- MODULE:{name}:END -->"
    pattern = re.compile(rf"\n?{re.escape(start)}.*?{re.escape(end)}\n?", re.DOTALL)
    if enabled:
        text = text.replace(start + "\n", "").replace(start, "")
        text = text.replace("\n" + end, "").replace(end, "")
        return text
    return pattern.sub("\n", text)

# 1. Update host.config.json
cfg = {
    "hostName": host_name,
    "modules": {
        "wiki": with_wiki,
        "hooks": with_hooks,
        "designGate": with_design,
    },
    "designRepos": design_repos if with_design else [],
    "childRepos": repos,
    "vaultPath": vault_path,
}
(root / "host.config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

# 2. Remove disabled module directories/files
if not with_wiki and (root / "wiki").exists():
    shutil.rmtree(root / "wiki")
if not with_hooks:
    if (root / "tools/hooks").exists():
        shutil.rmtree(root / "tools/hooks")
    if (root / ".agents/hooks.json").exists():
        (root / ".agents/hooks.json").unlink()
    if (root / "tools").exists() and not any((root / "tools").iterdir()):
        (root / "tools").rmdir()

# 3. Render AGENTS.md, CLAUDE.md, README.md, and wiki docs
targets = [root / "AGENTS.md", root / "CLAUDE.md", root / "README.md"]
if with_wiki:
    for rel in ("wiki/CLAUDE.md", "wiki/pages/overview.md", "wiki/index.md"):
        p = root / rel
        if p.is_file():
            targets.append(p)

for p in targets:
    if not p.is_file():
        continue
    s = p.read_text(encoding="utf-8")
    s = s.replace("{{HOST_NAME}}", host_name).replace("{{VAULT_PATH}}", vault_path)
    s = process_module_blocks(s, "WIKI", with_wiki)
    s = process_module_blocks(s, "HOOKS", with_hooks)
    s = process_module_blocks(s, "DESIGN", with_design)
    if p.name == "AGENTS.md" and repos:
        repo_lines = [f"- `{host_name}`（ここ）: 横断ルール（`AGENTS.md`）、設定（`host.config.json`）、スキル（`.agents/skills/`）。"]
        for r in repos:
            tag = "（デザインレビューゲート対象）" if (with_design and r in design_repos) else ""
            repo_lines.append(f"- `{r}/`: 独立実装リポジトリ（直下にクローン、`.gitignore` 除外）{tag}。")
        repo_lines.append("- 各子リポジトリ内では、そのリポジトリの `AGENTS.md`（無ければ `CLAUDE.md`）と `README.md` に従う。")
        s = re.sub(
            r"<!-- CHILD_REPOS:START -->.*?<!-- CHILD_REPOS:END -->",
            "\n".join(repo_lines),
            s,
            flags=re.DOTALL,
        )
    else:
        s = s.replace("<!-- CHILD_REPOS:START -->\n", "").replace("\n<!-- CHILD_REPOS:END -->", "")
    s = re.sub(r"\n{3,}", "\n\n", s).strip() + "\n"
    p.write_text(s, encoding="utf-8")

# 4. Update .gitignore with child repos
gi = root / ".gitignore"
if gi.is_file():
    gs = gi.read_text(encoding="utf-8")
    if repos:
        block = "# CHILD_REPOS_GITIGNORE_START\n" + "\n".join(f"/{r}/" for r in repos) + "\n# CHILD_REPOS_GITIGNORE_END"
        gs = re.sub(r"# CHILD_REPOS_GITIGNORE_START.*?# CHILD_REPOS_GITIGNORE_END", block, gs, flags=re.DOTALL)
    if not with_wiki:
        gs = re.sub(r"\n# LLM wiki.*$", "\n", gs, flags=re.DOTALL)
    gi.write_text(gs.rstrip() + "\n", encoding="utf-8")

# 5. Setup local .claude/skills symlinks & .claude/settings.local.json (gitignored)
claude_skills = root / ".claude/skills"
claude_skills.mkdir(parents=True, exist_ok=True)
agents_skills = root / ".agents/skills"
if agents_skills.is_dir():
    for d in sorted(agents_skills.iterdir()):
        if d.is_dir():
            link = claude_skills / d.name
            if link.is_symlink() or link.exists():
                continue
            link.symlink_to(Path("../..") / ".agents/skills" / d.name)

settings_path = root / ".claude/settings.local.json"
settings = {}
if settings_path.is_file():
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        settings = {}
dirs = settings.get("additionalDirectories") if isinstance(settings.get("additionalDirectories"), list) else []
if vault_path and vault_path not in dirs:
    dirs.append(vault_path)
settings["additionalDirectories"] = dirs
if with_hooks:
    settings["hooks"] = {
        "SessionStart": [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": "python3 tools/hooks/harness_guard.py --event session_start --format claude",
                        "timeout": 10,
                    }
                ]
            }
        ],
        "PreToolUse": [
            {
                "matcher": "Bash|Write|Edit|MultiEdit|NotebookEdit",
                "hooks": [
                    {
                        "type": "command",
                        "command": "python3 tools/hooks/harness_guard.py --event pre_tool_use --format claude",
                        "timeout": 10,
                    }
                ],
            }
        ],
    }
settings_path.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("Updated config, docs, .gitignore, and local .claude setup.")
PY

# 6. Optional skill packs via npx skills add
install_skill_pack() {
  local src=$1
  echo "==> Installing skill pack: $src"
  (cd "$ROOT" && npx --yes skills add "$src" -a universal claude-code -s '*' -y)
}

if [ "$SKIP_INSTALL" -eq 0 ]; then
  if [ "$WITH_DESIGN" -eq 1 ]; then
    for pack in \
      emilkowalski/skills \
      nextlevelbuilder/ui-ux-pro-max-skill \
      Leonxlnx/taste-skill \
      enesozturk/dimensional-drawing \
      elayadesign/ai-design-skills \
      pbakaus/impeccable \
      jakubkrehel/make-interfaces-feel-better \
      kaankiziltug/logo-design-skill \
      erkamyaman/unslop-anything; do
      install_skill_pack "$pack"
    done
  fi
  if [ "$WITH_DOCS_JP" -eq 1 ]; then
    install_skill_pack "coji/natural-japanese"
  fi
fi

echo "==> Done! Next steps:"
echo "    git status"
echo "    git add -A && git commit -m \"chore: initialize ${HOST_NAME} from host-template\""
