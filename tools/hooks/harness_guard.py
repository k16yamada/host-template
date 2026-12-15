#!/usr/bin/env python3
"""*-host 共通の 4 層ハーネス用ライフサイクル hook（host.config.json 連動）。

Antigravity (.agents/hooks.json) と Claude Code (.claude/settings.json) の
両方から呼べる共通スクリプト(標準ライブラリのみ)。

    python3 tools/hooks/harness_guard.py --event session_start --format antigravity
    python3 tools/hooks/harness_guard.py --event pre_tool_use --format antigravity
    python3 tools/hooks/harness_guard.py --event pre_tool_use --format claude

役割:
- SessionStart: wiki/pages/overview.md(ハイハイレイヤー)およびデザイン成果物 2 段階目視ゲートを読み込んで注入する。
- PreToolUse:
  1. エージェントのメモリ領域(~/.claude/projects/*/memory/ や MEMORY.md 等)への書き込みを deny。
  2. work/assumptions.md が残っているときの gh pr ready / gh pr merge / git merge を deny。
  3. host.config.json で designGate=true かつ designRepos に登録されたリポジトリ向け gh pr ready / gh pr merge で 2 段階目視ゲート確認の force_ask。
  4. gh issue create(ハイレイヤー確定の節目)で force_ask。
  5. tools/slides/render.py・slides/render.py の実行(スライド出力の節目)で force_ask。
  6. 非対象コマンドは Antigravity では "ask"(通常の許可フロー/キャッシュ維持)、Claude Code では無出力 exit 0。
"""
import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

OVERVIEW_REL = Path("wiki/pages/overview.md")
ASSUMPTIONS_REL = Path("work/assumptions.md")
HOST_CONFIG_REL = Path("host.config.json")


def load_host_config(repo_root: Path) -> dict:
    """host.config.json を探索して読み込む（子リポ配下から呼ばれた場合は親も1階層見る）。"""
    candidates = [repo_root / HOST_CONFIG_REL, repo_root.parent / HOST_CONFIG_REL]
    for cfg_path in candidates:
        if cfg_path.is_file():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, json.JSONDecodeError):
                pass
    return {}


def host_modules(cfg: dict) -> dict[str, bool]:
    mods = cfg.get("modules") if isinstance(cfg.get("modules"), dict) else {}
    return {
        "wiki": bool(mods.get("wiki", True)),
        "hooks": bool(mods.get("hooks", True)),
        "designGate": bool(mods.get("designGate", False)),
    }


def host_design_repo_names(cfg: dict) -> set[str]:
    if not host_modules(cfg)["designGate"]:
        return set()
    raw = cfg.get("designRepos")
    if not isinstance(raw, list):
        return set()
    return {str(x).strip().lower() for x in raw if isinstance(x, str) and str(x).strip()}
GH_URL_REPO_RE = re.compile(r"^https?://[^/\s]+/([^/\s]+/[^/\s]+)/(?:pull|issues)/\d+(?:[/?#].*)?$", re.IGNORECASE)
DESIGN_REVIEW_GATE_MSG = (
    "【デザイン成果物 ラフ先出し(15 分ルール) ＋ 2 段階目視ゲート】UI・LP・ポスター・スライド・動画・ブランドガイド等は、"
    "⓪ 敵対的レビューを掛ける前に必ず最短のラフ（動画は静止画ではなく再生可能な軽量ラフ MP4）を人間レビューへ先出しし、"
    "15 分以内に反応があれば敵対的レビュー前に修正、15 分反応がなければ自動で次段へ進んでください。"
    "納品・PR 提出前は ① 独立 Claude Opus 批評ワーカーで専用スキル（impeccable critique ＋ unslop-anything review）による"
    "目視敵対的レビュー→修正（最大 2 ラウンド）→ ② Gemini（Antigravity）オーナーの最終目視チェック、を通してください"
    "（UI・デザイン監査に Fable 不使用。狭スコープの小修正は重い敵対的レビューを省く）。"
)
MAX_OVERVIEW_CHARS = 8000
MAX_RECURSION_DEPTH = 4

SHELL_TOOLS = {"run_command", "bash"}
WRITE_TOOLS = {
    "write_file",
    "edit_file",
    "write_to_file",
    "write",
    "edit",
    "multiedit",
    "notebookedit",
    "replace_file_content",
    "multi_replace_file_content",
}
WRITE_PATH_KEYS = ("Path", "file_path", "TargetFile", "notebook_path", "path")

READ_ONLY_CMDS = {
    "cat", "head", "tail", "less", "more", "grep", "rg", "ls", "stat", "wc",
    "file", "find", "git", "echo", "printf", "true", "false", "test", "[",
}
COPY_DEST_CMDS = {"cp", "mv", "install"}

CLAUDE_MEMORY_RE = re.compile(r"(?:^|/)\.claude/projects/[^/\s'\"]+/memory(?:/|$|'|\")")
INLINE_LOCAL_MEMORY_RE = re.compile(
    r"""(?:^|[\s'"(])(?:\./)?(?:MEMORY\.md|memory/|\.claude/memory/|\.agents/memory/)""",
    re.IGNORECASE,
)
LOCAL_MEMORY_DIRS = ("memory", ".claude/memory", ".agents/memory")
WRITE_REDIRECT_OPS = {">", ">>", "&>", "&>>", ">|"}
INPUT_REDIRECT_OPS = {"<", "<<", "<<-", "<<<", "<&"}
ALL_REDIRECT_OPS = WRITE_REDIRECT_OPS | INPUT_REDIRECT_OPS | {">&"}
SEG_DELIM_OPS = {"&&", "||", ";", "|", "&", "\n", "(", ")", "{", "}"}


@dataclass
class ShellToken:
    text: str
    quoted: bool = False
    is_op: bool = False
    glued_to_next: bool = False


def load_payload(raw_text: str) -> dict:
    if not raw_text.strip():
        return {}
    try:
        data = json.loads(raw_text)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError as exc:
        print(f"harness_guard: JSON parse error: {exc}", file=sys.stderr)
        return {}


def find_repo_root(start: Path) -> Path:
    cur = start.resolve(strict=False)
    if cur.is_file():
        cur = cur.parent
    for candidate in (cur, *cur.parents):
        if (candidate / ".git").exists():
            return candidate
    return cur


def resolve_workspace_root(payload: dict, cwd_override: Path | None = None) -> Path:
    ws_list = [
        Path(w).resolve(strict=False)
        for w in (payload.get("workspacePaths") or [])
        if isinstance(w, str) and w
    ]
    cwd = cwd_override
    if cwd is None:
        cwd_raw = payload.get("cwd")
        if isinstance(cwd_raw, str) and cwd_raw:
            cwd = Path(cwd_raw).resolve(strict=False)

    if cwd is not None:
        for w in ws_list:
            try:
                cwd.relative_to(w)
                return find_repo_root(w)
            except ValueError:
                continue
        return find_repo_root(cwd)
    if ws_list:
        return find_repo_root(ws_list[0])
    return find_repo_root(Path.cwd())


def resolve_path(raw_path: str, base_dir: Path) -> Path:
    expanded = os.path.expanduser(raw_path.strip().strip("'\""))
    p = Path(expanded)
    if not p.is_absolute():
        p = base_dir / p
    return p.resolve(strict=False)


def is_forbidden_memory_path(raw_path: str, base_dir: Path, repo_root: Path) -> str | None:
    if not raw_path or not raw_path.strip():
        return None
    resolved = resolve_path(raw_path, base_dir)
    posix = resolved.as_posix()
    if CLAUDE_MEMORY_RE.search(posix):
        return (
            f"ブロック: エージェントのメモリ領域({raw_path})への書き込みは禁止です。"
            "覚えておくことは wiki に、作業中の前提は work/assumptions.md に書いてください。"
        )
    if resolved.name.lower() == "memory.md":
        return (
            f"ブロック: メモリファイル({raw_path})の作成・編集は禁止です。"
            "覚えておくことは wiki に、作業中の前提は work/assumptions.md に書いてください。"
        )
    try:
        rel = resolved.relative_to(repo_root.resolve(strict=False)).as_posix()
    except ValueError:
        rel = ""
    if rel:
        for prefix in LOCAL_MEMORY_DIRS:
            if rel == prefix or rel.startswith(prefix + "/"):
                return (
                    f"ブロック: メモリディレクトリ({raw_path})への書き込みは禁止です。"
                    "覚えておくことは wiki に、作業中の前提は work/assumptions.md に書いてください。"
                )
    return None


def tokenize_shell(command: str) -> list[ShellToken]:
    """クォート・行末コメント・ヒアドキュメント・行継続を扱う簡易 POSIX シェル字句解析。"""
    tokens: list[ShellToken] = []
    pending_heredocs: list[tuple[str, bool]] = []
    i = 0
    n = len(command)

    def read_heredoc_bodies(pos: int) -> int:
        nonlocal pending_heredocs
        while pending_heredocs and pos < n:
            delim, strip_tabs = pending_heredocs.pop(0)
            while pos < n:
                nl = command.find("\n", pos)
                if nl == -1:
                    line = command[pos:]
                    pos = n
                else:
                    line = command[pos:nl]
                    pos = nl + 1
                cmp_line = line.lstrip("\t") if strip_tabs else line
                if cmp_line.rstrip("\r") == delim:
                    break
        pending_heredocs = []
        return pos

    while i < n:
        ch = command[i]

        # バックスラッシュ改行による行継続は空白扱いせずそのまま消す
        if command.startswith("\\\n", i):
            i += 2
            continue
        if command.startswith("\\\r\n", i):
            i += 3
            continue

        # 空白(改行以外)
        if ch in " \t\r":
            i += 1
            continue

        # 改行(セグメント区切り + ヒアドキュメント本文の読み飛ばし)
        if ch == "\n":
            tokens.append(ShellToken("\n", False, True))
            i += 1
            if pending_heredocs:
                i = read_heredoc_bodies(i)
            continue

        # 語頭の # は行末までコメント(改行自体は残す)
        if ch == "#":
            nl = command.find("\n", i)
            i = n if nl == -1 else nl
            continue

        # ヒアドキュメント演算子 (<< / <<-)
        if command.startswith("<<-", i) or (command.startswith("<<", i) and not command.startswith("<<<", i)):
            strip_tabs = command.startswith("<<-", i)
            op = "<<-" if strip_tabs else "<<"
            tokens.append(ShellToken(op, False, True))
            i += len(op)
            while i < n and command[i] in " \t":
                i += 1
            delim_chars: list[str] = []
            while i < n and command[i] not in " \t\r\n;&|()<>":
                c = command[i]
                if c in ("'", '"'):
                    q = c
                    i += 1
                    while i < n and command[i] != q:
                        if q == '"' and command[i] == "\\" and i + 1 < n:
                            i += 1
                        delim_chars.append(command[i])
                        i += 1
                    if i < n:
                        i += 1
                elif c == "\\" and i + 1 < n:
                    delim_chars.append(command[i + 1])
                    i += 2
                else:
                    delim_chars.append(c)
                    i += 1
            delim = "".join(delim_chars)
            if delim:
                pending_heredocs.append((delim, strip_tabs))
                tokens.append(ShellToken(delim, True, False))
            continue

        # 多文字演算子
        matched_op = None
        for op in ("&>>", "&&", "||", ">>", "&>", ">|", ">&", "<&", ";;", "<<<"):
            if command.startswith(op, i):
                matched_op = op
                break
        if matched_op:
            tokens.append(ShellToken(matched_op, False, True))
            i += len(matched_op)
            continue

        # 1 文字演算子
        if ch in ";|&()<>":
            tokens.append(ShellToken(ch, False, True))
            i += 1
            continue

        # 通常トークン(クォート混在可)
        buf: list[str] = []
        was_quoted = False
        while i < n:
            if command.startswith("\\\n", i):
                i += 2
                continue
            if command.startswith("\\\r\n", i):
                i += 3
                continue
            c = command[i]
            if c in " \t\r\n;&|()<>":
                break
            if c == "'":
                was_quoted = True
                i += 1
                while i < n and command[i] != "'":
                    buf.append(command[i])
                    i += 1
                if i < n:
                    i += 1
            elif c == '"':
                was_quoted = True
                i += 1
                while i < n and command[i] != '"':
                    if command.startswith("\\\n", i):
                        i += 2
                        continue
                    if command.startswith("\\\r\n", i):
                        i += 3
                        continue
                    if command[i] == "\\" and i + 1 < n and command[i + 1] in ('"', "\\", "$", "`"):
                        buf.append(command[i + 1])
                        i += 2
                    else:
                        buf.append(command[i])
                        i += 1
                if i < n:
                    i += 1
            elif c == "\\" and i + 1 < n:
                was_quoted = True
                buf.append(command[i + 1])
                i += 2
            else:
                buf.append(c)
                i += 1
        glued = i < n and command[i] in "<>"
        word = "".join(buf)
        if not was_quoted and word in ("{", "}"):
            tokens.append(ShellToken(word, False, True))
        elif word or was_quoted:
            tokens.append(ShellToken(word, was_quoted, False, glued_to_next=glued))

    return tokens


def split_command_segments(command: str) -> list[list[ShellToken]]:
    tokens = tokenize_shell(command)
    segments: list[list[ShellToken]] = []
    cur: list[ShellToken] = []
    for tok in tokens:
        if tok.is_op and tok.text in SEG_DELIM_OPS:
            if cur:
                segments.append(cur)
                cur = []
            continue
        cur.append(tok)
    if cur:
        segments.append(cur)
    return segments


def strip_redirections(tokens: list[ShellToken]) -> tuple[list[ShellToken], list[str]]:
    """セグメントからリダイレクトを取り出し、(実コマンドトークン列, 書き込み先一覧) を返す。"""
    cmd_tokens: list[ShellToken] = []
    write_targets: list[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]

        # 空白なしで隣接した fd 番号(例: 2>&1, 1>file)は fd プレフィックスとして読み飛ばす
        if (
            not tok.quoted
            and not tok.is_op
            and tok.glued_to_next
            and tok.text.isdigit()
            and i + 1 < n
            and tokens[i + 1].is_op
            and tokens[i + 1].text in ALL_REDIRECT_OPS
        ):
            i += 1
            tok = tokens[i]

        if tok.is_op and tok.text in WRITE_REDIRECT_OPS:
            if i + 1 < n and not tokens[i + 1].is_op:
                write_targets.append(tokens[i + 1].text)
                i += 2
                continue
            i += 1
            continue

        if tok.is_op and tok.text == ">&":
            if i + 1 < n and not tokens[i + 1].is_op:
                nxt = tokens[i + 1].text
                # 数字(fd 複製)や "-" (クローズ) 以外は bash の stdout+stderr ファイルリダイレクト
                if not (nxt == "-" or nxt.isdigit()):
                    write_targets.append(nxt)
                i += 2
                continue
            i += 1
            continue

        if tok.is_op and tok.text in INPUT_REDIRECT_OPS:
            i += 2 if (i + 1 < n and not tokens[i + 1].is_op) else 1
            continue

        cmd_tokens.append(tok)
        i += 1
    return cmd_tokens, write_targets


def strip_command_wrappers(tokens: list[str]) -> list[str]:
    """env / command / nohup / time / timeout / sudo / ! / 環境変数代入を剥がす。"""
    i = 0
    n = len(tokens)
    while i < n:
        t = tokens[i]
        if t in ("!", "env", "command", "nohup", "time"):
            i += 1
            while i < n and tokens[i].startswith("-"):
                i += 1
            continue
        if t == "timeout":
            i += 1
            while i < n and tokens[i].startswith("-"):
                if tokens[i] in ("-k", "-s", "--kill-after", "--signal") and i + 1 < n:
                    i += 2
                else:
                    i += 1
            if i < n:
                i += 1
            continue
        if t == "sudo":
            i += 1
            while i < n and tokens[i].startswith("-"):
                if tokens[i] in ("-u", "-g", "-C", "-p", "-h", "-r", "-t") and i + 1 < n:
                    i += 2
                else:
                    i += 1
            continue
        if "=" in t and not t.startswith("-") and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            i += 1
            continue
        break
    return tokens[i:]


def extract_shell_c_script(tokens: list[str]) -> str | None:
    """bash -o pipefail -c '...' / sh -lc '...' から実行スクリプトを取り出す。"""
    if not tokens or Path(tokens[0]).name not in ("bash", "sh", "zsh", "dash"):
        return None
    i = 1
    n = len(tokens)
    while i < n:
        t = tokens[i]
        if t == "--":
            return None
        if t in ("-o", "+o", "-O", "+O") and i + 1 < n:
            i += 2
            continue
        if t.startswith("-") and not t.startswith("--") and "c" in t[1:]:
            return tokens[i + 1] if i + 1 < n else None
        if t.startswith(("-", "+")):
            i += 1
            continue
        return None
    return None


def extract_git_subcommand(tokens: list[str]) -> tuple[str | None, str | None, list[str]]:
    """git コマンドから (-C のパス, サブコマンド, 残りの引数) を返す。"""
    if not tokens or Path(tokens[0]).name != "git":
        return None, None, []
    repo_dir = None
    i = 1
    n = len(tokens)
    while i < n:
        t = tokens[i]
        if t == "-C" and i + 1 < n:
            repo_dir = tokens[i + 1]
            i += 2
            continue
        if t.startswith("-C") and len(t) > 2:
            repo_dir = t[2:]
            i += 1
            continue
        if t in ("-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix") and i + 1 < n:
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        return repo_dir, t, tokens[i + 1 :]
    return repo_dir, None, []


def extract_gh_subcommands(tokens: list[str]) -> tuple[list[str], list[str]]:
    """gh コマンドから (サブコマンド列最大2語, 全引数) を返す。"""
    if not tokens or Path(tokens[0]).name != "gh":
        return [], []
    subs: list[str] = []
    i = 1
    n = len(tokens)
    while i < n and len(subs) < 2:
        t = tokens[i]
        if t in ("-R", "--repo", "--hostname") and i + 1 < n:
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        subs.append(t)
        i += 1
    return subs, tokens[1:]


def extract_gh_repo_flag(args: list[str]) -> str | None:
    i = 0
    while i < len(args):
        t = args[i]
        if t in ("-R", "--repo") and i + 1 < len(args):
            return args[i + 1]
        if t.startswith("--repo="):
            return t.split("=", 1)[1]
        if t.startswith("-R") and len(t) > 2:
            return t[2:]
        i += 1
    return None


def normalize_repo_slug(spec: str) -> str:
    s = spec.strip().rstrip("/")
    if s.endswith(".git"):
        s = s[:-4]
    m = re.search(r"([^/:]+/[^/:]+)$", s)
    return (m.group(1) if m else s).lower()


def current_origin_slug(repo_root: Path) -> str | None:
    try:
        r = subprocess.run(
            ["git", "-C", str(repo_root), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    url = r.stdout.strip()
    return normalize_repo_slug(url) if url else None


def extract_gh_target_repo(gh_all: list[str]) -> str | None:
    repo_flag = extract_gh_repo_flag(gh_all)
    if repo_flag:
        return repo_flag
    for tok in gh_all:
        m = GH_URL_REPO_RE.match(tok.strip())
        if m:
            return m.group(1)
    return None


def is_same_repo_for_gh(gh_all: list[str], target_root: Path) -> bool:
    target_repo = extract_gh_target_repo(gh_all)
    if not target_repo:
        return True
    origin_slug = current_origin_slug(target_root)
    if not origin_slug:
        return True
    return normalize_repo_slug(target_repo) == origin_slug


def is_design_repo_for_gh(gh_all: list[str], target_root: Path, cfg: dict | None = None) -> bool:
    design_names = host_design_repo_names(cfg if cfg is not None else load_host_config(target_root))
    if not design_names:
        return False
    target_repo = extract_gh_target_repo(gh_all)
    slug = normalize_repo_slug(target_repo) if target_repo else current_origin_slug(target_root)
    if not slug:
        return False
    repo_name = slug.rsplit("/", 1)[-1]
    return repo_name in design_names


def is_slide_render_exec(tokens: list[str]) -> bool:
    if not tokens:
        return False
    head = Path(tokens[0]).name
    if head in READ_ONLY_CMDS or head in ("bash", "sh", "zsh", "dash"):
        return False
    if tokens[0].endswith("tools/slides/render.py") or head == "render.py":
        return True

    # uv run <cmd ...> / uv run -m <mod>
    if head == "uv" and len(tokens) >= 3 and tokens[1] == "run":
        i = 2
        while i < len(tokens):
            t = tokens[i]
            if t == "--":
                i += 1
                break
            if t == "-m" and i + 1 < len(tokens):
                return tokens[i + 1] in ("tools.slides.render", "slides.render", "render")
            if t in ("--python", "-p", "--with", "--directory", "--project", "--env-file") and i + 1 < len(tokens):
                i += 2
                continue
            if t.startswith("-"):
                i += 1
                continue
            break
        return is_slide_render_exec(tokens[i:]) if i < len(tokens) else False

    # python / python3 ...
    if re.match(r"^python(\d+(\.\d+)?)?$", head):
        i = 1
        n = len(tokens)
        while i < n:
            t = tokens[i]
            if t == "--":
                i += 1
                break
            if t == "-c":
                return False
            if t == "-m":
                mod = tokens[i + 1] if i + 1 < n else ""
                return mod in ("tools.slides.render", "slides.render", "render")
            if t in ("-W", "-X", "--check-hash-based-pycs") and i + 1 < n:
                i += 2
                continue
            if t.startswith("-"):
                i += 1
                continue
            return t.endswith("tools/slides/render.py") or Path(t).name == "render.py"
        if i < n:
            return tokens[i].endswith("tools/slides/render.py") or Path(tokens[i]).name == "render.py"
    return False


def extract_copy_dests(tokens: list[str]) -> list[str]:
    """cp / mv / install の書き込み先パスだけを返す(移動元・コピー元の退避を誤爆しない)。"""
    dests: list[str] = []
    positionals: list[str] = []
    i = 1
    n = len(tokens)
    while i < n:
        t = tokens[i]
        if t == "--":
            positionals.extend(tokens[i + 1 :])
            break
        if t in ("-t", "--target-directory") and i + 1 < n:
            dests.append(tokens[i + 1])
            i += 2
            continue
        if t.startswith("--target-directory="):
            dests.append(t.split("=", 1)[1])
            i += 1
            continue
        if t.startswith("-t") and len(t) > 2:
            dests.append(t[2:])
            i += 1
            continue
        if t in ("-S", "--suffix", "-m", "-o", "-g") and i + 1 < n:
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        positionals.append(t)
        i += 1
    if dests:
        return dests
    return [positionals[-1]] if len(positionals) >= 2 else positionals


def extract_inline_code_args(tokens: list[str]) -> list[str]:
    """python -c / perl -e / ruby -e / node -e のインラインコード引数だけを返す。"""
    if not tokens:
        return []
    head = Path(tokens[0]).name
    is_py = bool(re.match(r"^python(\d+(\.\d+)?)?$", head))
    is_other = head in ("perl", "ruby", "node")
    if not (is_py or is_other):
        return []
    flags = {"-c"} if is_py else {"-e", "-E"}
    code_args: list[str] = []
    i = 1
    n = len(tokens)
    while i < n:
        t = tokens[i]
        if t == "--":
            break
        if t in flags and i + 1 < n:
            code_args.append(tokens[i + 1])
            if is_py:
                break
            i += 2
            continue
        if not t.startswith("-"):
            break
        i += 1
    return code_args


def check_shell_memory_write(
    tokens: list[str], write_targets: list[str], base_dir: Path, repo_root: Path
) -> str | None:
    # 1. リダイレクト書き込み先
    for target in write_targets:
        reason = is_forbidden_memory_path(target, base_dir, repo_root)
        if reason:
            return reason

    if not tokens:
        return None
    head = Path(tokens[0]).name

    # 2. tee / touch / mkdir (全位置引数)
    if head in ("tee", "touch", "mkdir"):
        for tok in tokens[1:]:
            if tok.startswith("-"):
                continue
            reason = is_forbidden_memory_path(tok, base_dir, repo_root)
            if reason:
                return reason

    # 3. cp / mv / install (書き込み先のみ。退避用の移動元・コピー元は通す)
    if head in COPY_DEST_CMDS:
        for dest in extract_copy_dests(tokens):
            reason = is_forbidden_memory_path(dest, base_dir, repo_root)
            if reason:
                return reason
        return None

    # 4. sed -i (インプレース編集)
    if head == "sed" and any(
        t == "--in-place"
        or t.startswith("--in-place=")
        or (t.startswith("-") and not t.startswith("--") and "i" in t[1:])
        for t in tokens[1:]
    ):
        for tok in tokens[1:]:
            if tok.startswith("-"):
                continue
            reason = is_forbidden_memory_path(tok, base_dir, repo_root)
            if reason:
                return reason

    # 5. 非読み取りコマンドの引数に Claude メモリ領域
    if head not in READ_ONLY_CMDS:
        for tok in tokens[1:]:
            if CLAUDE_MEMORY_RE.search(tok):
                return (
                    f"ブロック: エージェントのメモリ領域({tok})への操作は禁止です。"
                    "覚えておくことは wiki に、作業中の前提は work/assumptions.md に書いてください。"
                )

    # 6. インラインスクリプト実行(-c/-e)のコード引数にローカルメモリパス
    for code in extract_inline_code_args(tokens):
        if INLINE_LOCAL_MEMORY_RE.search(code):
            return (
                "ブロック: スクリプト経由のメモリファイル/ディレクトリへの書き込みは禁止です。"
                "覚えておくことは wiki に、作業中の前提は work/assumptions.md に書いてください。"
            )
    return None


def evaluate_command(command: str, cwd: Path, repo_root: Path, depth: int = 0) -> tuple[str, str]:
    """コマンド文字列を検査し ("pass"|"deny"|"force_ask", reason) を返す。"""
    if not command.strip() or depth > MAX_RECURSION_DEPTH:
        return "pass", ""

    force_ask_reasons: list[str] = []
    current_dir = cwd.resolve(strict=False)
    prev_dir = current_dir

    for raw_seg in split_command_segments(command):
        cmd_toks, write_targets = strip_redirections(raw_seg)
        tokens = strip_command_wrappers([t.text for t in cmd_toks])

        # 1. リダイレクト・シェルコマンド経由のメモリ書き込み禁止 (deny)
        mem_reason = check_shell_memory_write(tokens, write_targets, current_dir, repo_root)
        if mem_reason:
            return "deny", mem_reason

        if not tokens:
            continue

        # cd / cd - を追跡
        if tokens[0] == "cd":
            if len(tokens) == 1:
                prev_dir, current_dir = current_dir, Path.home().resolve(strict=False)
            elif tokens[1] == "-":
                current_dir, prev_dir = prev_dir, current_dir
            elif not tokens[1].startswith("-"):
                prev_dir, current_dir = current_dir, resolve_path(tokens[1], current_dir)
            continue

        # bash -c / sh -c の再帰評価
        nested_script = extract_shell_c_script(tokens)
        if nested_script is not None:
            sub_dec, sub_reason = evaluate_command(nested_script, current_dir, repo_root, depth + 1)
            if sub_dec == "deny":
                return "deny", sub_reason
            if sub_dec == "force_ask" and sub_reason:
                force_ask_reasons.append(sub_reason)
            continue

        # 2. git merge 時の work/assumptions.md 残存チェック (deny)
        git_dir, git_sub, git_args = extract_git_subcommand(tokens)
        if git_sub == "merge":
            if "--abort" in git_args or "--quit" in git_args:
                continue
            target_dir = resolve_path(git_dir, current_dir) if git_dir else current_dir
            target_root = find_repo_root(target_dir)
            if (target_root / ASSUMPTIONS_REL).exists():
                return (
                    "deny",
                    "ブロック: work/assumptions.md が残っています。"
                    "ハイ・ハイハイとの矛盾を確認し、残す分を wiki へ移して work/assumptions.md を削除してからマージしてください。",
                )

        # 3. gh pr ready / gh pr merge / gh issue create
        gh_subs, gh_all = extract_gh_subcommands(tokens)
        if gh_subs == ["pr", "ready"] or gh_subs == ["pr", "merge"]:
            if gh_subs == ["pr", "ready"] and "--undo" in gh_all:
                continue
            target_root = find_repo_root(current_dir)
            if is_same_repo_for_gh(gh_all, target_root) and (target_root / ASSUMPTIONS_REL).exists():
                cmd_label = " ".join(["gh", *gh_subs])
                return (
                    "deny",
                    f"ブロック: work/assumptions.md が残っているため {cmd_label} を止めました。"
                    "上の層との矛盾を確認し、残す分だけ wiki へ移して work/assumptions.md を削除してから実行してください。",
                )
            if is_design_repo_for_gh(gh_all, target_root, load_host_config(repo_root)):
                cmd_label = " ".join(["gh", *gh_subs])
                force_ask_reasons.append(
                    f"デザイン成果物 PR 確認({cmd_label}): "
                    "⓪ 敵対的レビュー前のラフ先出し(15 分人間レビュー) → "
                    "① 独立 Claude Opus 批評ワーカーによる専用スキル(impeccable critique ＋ unslop-anything review)目視敵対的レビュー→修正 "
                    "→ ② Gemini オーナーによる最終目視チェック、を完了しているか確認してください。"
                )
        elif gh_subs == ["issue", "create"]:
            target_root = find_repo_root(current_dir)
            if is_same_repo_for_gh(gh_all, target_root):
                force_ask_reasons.append(
                    "ハイレイヤー(Issue 作成)の確認: wiki/pages/overview.md(ハイハイレイヤー)と矛盾していないか、"
                    "目的とアウトラインが山田さんの意図どおりか確認してください。"
                )

        # 4. スライド描画コマンド実行時の確認 (force_ask)
        if is_slide_render_exec(tokens):
            force_ask_reasons.append(
                "スライド作成(ボトム実行前)の確認: アウトライン・流れ(ハイレイヤー)と"
                "デザインの規則(ミッドレイヤー)が確定しているか確認し、"
                "出力後は ⓪ 敵対的レビュー前のラフ先出し(15 分人間レビュー) → ① Claude Opus 専用スキル(impeccable critique ＋ unslop-anything review)目視レビュー → ② Gemini 最終目視チェックを通してください。"
            )

    if force_ask_reasons:
        return "force_ask", " / ".join(dict.fromkeys(force_ask_reasons))
    return "pass", ""


def extract_tool_info(payload: dict) -> tuple[str, dict]:
    tc = payload.get("toolCall")
    if isinstance(tc, dict):
        name = str(tc.get("name", "")).lower()
        args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
        return name, args
    name = str(payload.get("tool_name", "")).lower()
    args = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    return name, args


def evaluate_pre_tool_use(payload: dict) -> tuple[str, str]:
    tool_name, args = extract_tool_info(payload)
    arg_cwd = args.get("Cwd") or args.get("cwd") if tool_name in SHELL_TOOLS else None
    payload_cwd = payload.get("cwd")
    cwd_str = (
        arg_cwd
        if (isinstance(arg_cwd, str) and arg_cwd)
        else (payload_cwd if isinstance(payload_cwd, str) and payload_cwd else None)
    )
    cwd_override = Path(cwd_str).resolve(strict=False) if cwd_str else None

    repo_root = resolve_workspace_root(payload, cwd_override=cwd_override)
    cwd = cwd_override if cwd_override is not None else repo_root

    if tool_name in WRITE_TOOLS:
        for key in WRITE_PATH_KEYS:
            val = args.get(key)
            if isinstance(val, str) and val:
                reason = is_forbidden_memory_path(val, cwd, repo_root)
                if reason:
                    return "deny", reason
        return "pass", ""

    if tool_name in SHELL_TOOLS:
        cmd = args.get("CommandLine") or args.get("command") or ""
        if isinstance(cmd, str):
            return evaluate_command(cmd, cwd, repo_root)
        return "pass", ""

    return "pass", ""


def build_session_start_message(payload: dict) -> str:
    repo_root = resolve_workspace_root(payload)
    cfg = load_host_config(repo_root)
    mods = host_modules(cfg)
    raw_name = cfg.get("hostName")
    host_name = raw_name if (isinstance(raw_name, str) and raw_name and "{{" not in raw_name) else repo_root.name
    overview_path = repo_root / OVERVIEW_REL
    assumptions_path = repo_root / ASSUMPTIONS_REL
    parts: list[str] = []
    if mods["wiki"]:
        parts.append(
            f"【4 層ハーネス({host_name})】作業はハイハイ(wiki/pages/overview.md)→ハイ→ミッド→ボトムの順に上から確定させ、"
            "矛盾があれば必ず止めて議論してください。"
        )
    else:
        parts.append(
            f"【ハーネス({host_name})】事前情報で判断できない事項は山田へ確認し、エージェントメモリへの書き込みは行わず vault を参照してください。"
        )
    if mods["designGate"]:
        parts.append(DESIGN_REVIEW_GATE_MSG)
    if mods["wiki"]:
        if overview_path.is_file():
            content = overview_path.read_text(encoding="utf-8", errors="replace").strip()
            if len(content) > MAX_OVERVIEW_CHARS:
                content = content[:MAX_OVERVIEW_CHARS] + "\n...(省略。全文は wiki/pages/overview.md を参照)"
            parts.append(f"--- {OVERVIEW_REL.as_posix()} ---\n{content}")
        else:
            parts.append(
                f"注意: {OVERVIEW_REL.as_posix()} がまだ作成されていません。"
                "ハイハイレイヤーの照合には山田さんとの確認・作成が必要です。"
            )
    if assumptions_path.is_file():
        parts.append(
            f"注意: 作業中の {ASSUMPTIONS_REL.as_posix()} が残っています。"
            "作業完了・マージ前に上の層との矛盾を確認し、残す分だけ wiki へ移して削除してください。"
        )
    return "\n\n".join(parts)


def emit_session_start(payload: dict, fmt: str) -> int:
    msg = build_session_start_message(payload)
    if fmt == "claude":
        print(msg)
        return 0
    print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}, ensure_ascii=False))
    return 0


def emit_pre_tool_use(payload: dict, fmt: str) -> int:
    decision, reason = evaluate_pre_tool_use(payload)
    if fmt == "claude":
        if decision == "deny":
            print(reason, file=sys.stderr)
            return 2
        if decision == "force_ask":
            out = {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": reason,
                }
            }
            print(json.dumps(out, ensure_ascii=False))
            return 0
        return 0

    # Antigravity: "allow" は危険コマンドまで自動承認してしまうため、非対象は "ask"(通常許可/キャッシュ維持)
    ag_decision = "ask" if decision == "pass" else decision
    out: dict[str, str] = {"decision": ag_decision}
    if reason:
        out["reason"] = reason
    print(json.dumps(out, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="host-template 4-layer harness hook")
    parser.add_argument("--event", choices=("session_start", "pre_tool_use"), required=True)
    parser.add_argument("--format", choices=("antigravity", "claude"), default="antigravity")
    args = parser.parse_args(argv)
    payload = load_payload(sys.stdin.read())
    if args.event == "session_start":
        return emit_session_start(payload, args.format)
    return emit_pre_tool_use(payload, args.format)


if __name__ == "__main__":
    sys.exit(main())
