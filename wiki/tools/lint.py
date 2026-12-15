#!/usr/bin/env python3
"""wiki の機械検査(モデル無し)と、--llm での LLM 検査。

    python3 tools/lint.py [--root DIR] [--llm [--dry-run]] [--json]
    python3 tools/lint.py --selftest

機械検査は 9 項目: 壊れた wikilink / 名前だけの wikilink(引用の外) / 孤立ページ /
frontmatter 欠落・語彙外 / sources の raw が manifest に無い / manifest に在る raw が手元に無い / stale-source(原文が変わったのに再 ingest されていない) /
index.md が古い / vocab の別名で張られたリンク(指摘のみ、自動修正はしない)。
指摘 1 件 1 行 `<種別>\t<ファイル>\t<詳細>`、N>0 なら exit 1。
別リポの wiki/tools/lint.py を土台に、この wiki の schema(raw はローカルのみ・
vocab.tsv)に合わせて検査を足した。
個別面談・聞き取りの原文と非公開の実名はこのリポに置かない(wiki/CLAUDE.md §4 の 6)ので、
それを前提にした除外検査は持たない。
"""
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import index as index_tool  # noqa: E402  (同じ frontmatter パーサを使い回す)

LINK = re.compile(r"\[\[([^\]\n]+)\]\]")
NEED = ("title", "type", "summary", "origin", "sources", "status", "created", "updated")
VOCAB = {
    "type": {"note", "entity", "concept", "project", "experiment", "synthesis", "overview"},
    "origin": {"human", "ai", "derived"},
    "status": {"active", "stale", "rejected"},
}
SKIP_LLM = ("rate limit", "usage limit")
HUB_DIRS = {"entities", "concepts", "projects", "experiments"}
INGEST_LOG_RE = re.compile(r"^## \[(\d{4}-\d{2}-\d{2}) [\d:]+\] ingest \| (raw/\S+) \| sha=([0-9a-f]{12})")


def read(p):
    try:
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def load_manifest(root):
    """raw_path -> sha12 の dict。tools/state/raw_manifest.tsv が無ければ空。"""
    path = root / "tools/state/raw_manifest.tsv"
    out = {}
    for line in read(path).splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) >= 2:
            out[cols[0]] = cols[1]
    return out


def load_vocab(root):
    """(canonical 表記の集合, 別名 -> 表記 の dict) を返す。tools/state/vocab.tsv が無ければ空。"""
    path = root / "tools/state/vocab.tsv"
    canon, alias_of = set(), {}
    for line in read(path).splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) < 2:
            continue
        name = cols[1].strip()
        canon.add(name)
        for alias in (cols[2].split(";") if len(cols) > 2 else []):
            alias = alias.strip()
            if alias:
                alias_of[alias] = name
    return canon, alias_of


def last_ingest_shas(root):
    """raw_path -> 最新の ingest sha12(log.md を先頭から読んで上書きする=最後が最新)。"""
    out = {}
    for line in read(root / "log.md").splitlines():
        m = INGEST_LOG_RE.match(line)
        if m:
            out[m.group(2)] = m.group(3)
    return out


def frontmatter(text):
    return index_tool.frontmatter(text)


def resolve(root, target, byname, manifest):
    """wikilink の指す先が在るか。pages/ はファイル、raw/ は manifest で判定する。"""
    t = target.split("|")[0].split("#")[0].strip()
    if not t:
        return False
    if t.startswith("raw/"):
        tt = t if t.endswith(".md") else t + ".md"
        return t in manifest or tt in manifest
    if any((root / c).is_file() for c in (t, t + ".md")):
        return True
    return "/" not in t and len(byname.get(t, byname.get(t + ".md", ()))) == 1


def raw_missing_local(root, t):
    """manifest に在る raw が、手元に複写されているはずの所(raw/<最上段> が在る)に無い。
    raw/<最上段> ごと無い複製(worktree など)では判定しない。"""
    parts = t.split("/")
    if len(parts) < 3 or not (root / "raw" / parts[1]).is_dir():
        return False
    return not any((root / c).is_file() for c in (t, t + ".md"))


def check(root):
    """指摘 (種別, ファイル, 詳細) のリストを返す。"""
    out = []
    pages = sorted(p for p in root.glob("pages/**/*.md") if p.is_file())
    index_text = read(root / "index.md")
    manifest = load_manifest(root)
    vocab_canon, alias_of = load_vocab(root)
    byname = {}
    for f in root.rglob("pages/**/*"):
        if f.is_file():
            byname.setdefault(f.name, []).append(f)

    linked = set()
    for src, text in [(root / "index.md", index_text)] + [(p, read(p)) for p in pages]:
        rel = src.relative_to(root).as_posix()
        for m in LINK.finditer(text):
            t = m.group(1).split("|")[0].split("#")[0].strip()
            linked.add(t)
            linked.add(t + ".md")
            if not resolve(root, m.group(1), byname, manifest):
                out.append(("broken-link", rel, "[[%s]] の指す先が無い" % m.group(1)))
            elif t.startswith("raw/") and raw_missing_local(root, t):
                out.append(("raw-missing-local", rel, "[[%s]] は manifest に在るが手元の raw に無い(sync.py を回す)" % t))
            stem = Path(t).stem
            # 別名の検査はハブを指すリンクだけ(pages/notes/RECORD_REPLAY.md のようなソース
            # ノートの名前が別名と一致しても誤りではない)。[[名前]] は解決先のディレクトリで見る。
            dirs = {Path(t).parent.name} if "/" in t else {
                f.parent.name for f in byname.get(t, []) + byname.get(t + ".md", [])}
            if stem in alias_of and dirs & HUB_DIRS:
                out.append(("alias-link", rel, "[[%s]] は別名。表記は「%s」" % (t, alias_of[stem])))

    for p in pages:
        rel = p.relative_to(root).as_posix()
        text = read(p)
        if rel not in index_text and rel not in linked and p.stem not in linked:
            out.append(("orphan", rel, "index.md にも他ページのリンクにも出てこない"))
        fm = frontmatter(text)
        if not fm:
            out.append(("frontmatter", rel, "先頭が --- で始まらない(frontmatter 無し)"))
            continue
        for k in NEED:
            if not fm.get(k):
                out.append(("frontmatter", rel, "%s が無い" % k))
        for k, allowed in VOCAB.items():
            if fm.get(k) and fm[k] not in allowed:
                out.append(("frontmatter", rel, "%s: %s は規約の語彙外" % (k, fm[k])))
        for s in re.findall(r"[^,\[\]\s]+", fm.get("sources", "").strip("[]")):
            s = s.strip("\"'")
            if s.startswith("raw/"):
                st = s if s.endswith(".md") else s + ".md"
                if s not in manifest and st not in manifest:
                    out.append(("missing-source", rel, "sources の %s が manifest に無い" % s))
                elif raw_missing_local(root, s):
                    out.append(("raw-missing-local", rel, "sources の %s は manifest に在るが手元の raw に無い(sync.py を回す)" % s))
            elif s and not (root / s).exists():
                out.append(("missing-source", rel, "sources の %s が無い" % s))
        if fm.get("status") == "rejected" and rel in index_text:
            out.append(("rejected-in-index", rel, "status: rejected なのに index.md に行が残っている"))

        for n, line in enumerate(text.splitlines(), 1):
            # 規約 9: wikilink はパスで書く。引用(>)の中は原文の字面なので見ない。
            if not line.lstrip().startswith(">"):
                for m in LINK.finditer(line):
                    t = m.group(1).split("|")[0].split("#")[0].strip()
                    if t and "/" not in t:
                        out.append(("name-link", rel, "%d 行目の [[%s]] は名前だけ。pages/ か raw/ からのパスで書く" % (n, t)))

    # stale-source: manifest の sha と、その raw を最後に ingest したときの sha が違う
    latest = last_ingest_shas(root)
    for raw_path, sha in sorted(manifest.items()):
        ingested = latest.get(raw_path)
        if ingested is not None and ingested != sha:
            out.append(("stale-source", raw_path, "manifest sha=%s だが最後の ingest は sha=%s" % (sha, ingested)))

    # index.md が古い
    if index_tool.build(root) != index_text:
        out.append(("stale-index", "index.md", "pages/ の frontmatter と一致しない(tools/index.py を実行)"))

    return out


def llm_prompt(root):
    guide = read(root / "tools/prompts/lint.md")
    if not guide:
        sys.exit("tools/prompts/lint.md が無い")
    parts = [guide, "", "=== index.md ===", read(root / "index.md")]
    cutoff = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    recent = []
    for p in sorted(root.glob("pages/**/*.md")):
        fm = frontmatter(read(p))
        if fm.get("updated", "") >= cutoff:
            recent.append((fm["updated"], p))
    total = 0
    for _, p in sorted(recent, reverse=True)[:30]:
        text = read(p)
        if total + len(text) > 60000:
            break
        total += len(text)
        parts += ["", "=== %s ===" % p.relative_to(root).as_posix(), text]
    return "\n".join(parts)


def run_llm(root, dry):
    prompt = llm_prompt(root)
    if dry:
        print("\n".join(prompt.splitlines()[:30]))
        return 0
    r = subprocess.run(["claude", "-p", "--model", "opus"], input=prompt,
                        capture_output=True, text=True)
    if r.returncode != 0 or any(w in r.stdout.lower() for w in SKIP_LLM):
        print("RATE_LIMIT", file=sys.stderr)
        print(r.stderr[-2000:], file=sys.stderr)
        sys.exit(75)
    a = subprocess.run([sys.executable, str(root / "tools/apply.py"), "--root", str(root)],
                        input=r.stdout, text=True)
    return a.returncode


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "pages/notes").mkdir(parents=True)
        (root / "raw/dl").mkdir(parents=True)
        (root / "raw/dl/a.md").write_text("a", encoding="utf-8")
        (root / "tools/state").mkdir(parents=True)
        (root / "tools/state/raw_manifest.tsv").write_text(
            "raw/dl/a.md\t0\nraw/dl/moved.md\t0\nraw/eg/b.md\t0\n", encoding="utf-8")
        (root / "pages/notes/y.md").write_text("y", encoding="utf-8")
        (root / "pages/x.md").write_text(
            "---\ntitle: t\ntype: note\nsummary: s\norigin: human\n"
            "sources: [raw/dl/moved.md]\nstatus: active\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n"
            "[[y]] と [[pages/notes/y.md]]\n"
            "> 原文の字面の [[y]]\n"
            "[[raw/dl/a.md]] [[raw/dl/moved.md]] [[raw/eg/b.md]]\n",
            encoding="utf-8",
        )
        got = check(root)
        names = [d for k, _, d in got if k == "name-link"]
        assert len(names) == 1 and "[[y]]" in names[0] and names[0].startswith("11 行目"), names
        local = [d for k, _, d in got if k == "raw-missing-local"]
        # moved はリンクと sources の 2 件。raw/eg ごと無い b は判定しない。a は手元に在る
        assert len(local) == 2 and all("moved" in d for d in local), local

    print("selftest ok")


def main(argv):
    if "--selftest" in argv:
        return selftest()
    root = Path(__file__).resolve().parent.parent
    if "--root" in argv:
        i = argv.index("--root")
        root = Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
    dry = "--dry-run" in argv
    if dry and "--llm" not in argv:
        sys.exit("--dry-run は --llm と一緒のときだけ有効")
    issues = check(root)
    if "--json" in argv:
        print(json.dumps([{"kind": k, "file": f, "detail": d} for k, f, d in issues],
                          ensure_ascii=False, indent=2))
    else:
        for k, f, d in issues:
            print("%s\t%s\t%s" % (k, f, d))
        print("lint: %d issues" % len(issues))
    rc = run_llm(root, dry) if "--llm" in argv else 0
    sys.exit(rc or (1 if issues else 0))


if __name__ == "__main__":
    main(sys.argv[1:])
