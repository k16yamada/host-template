#!/usr/bin/env python3
"""pages/ の frontmatter から index.md を作り直す(モデル無し、冪等)。

    python3 tools/index.py [--root DIR] [--check]

--check は現在の index.md と再生成結果が一致するかだけを見て、違えば diff 無しで exit 1。
index.md は LLM が書く場所ではない(wiki/CLAUDE.md)。summary は各ページの frontmatter が持つ。
"""
import sys
from pathlib import Path

SECTIONS = [
    ("overview", "overview"),
    ("concept", "concept"),
    ("project", "project"),
    ("experiment", "experiment"),
    ("entity", "entity"),
]
KIND_ORDER = [
    "interview", "meeting", "knowledge", "project-doc", "progress-report",
    "self-interview", "live-session", "design-doc", "research", "ai-doc", "other",
]


def frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fm = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, _, v = line.partition(":")
            fm[k.strip()] = v.strip()
    return fm


def row(fm, rel):
    title = fm.get("title", Path(rel).stem)
    summary = fm.get("summary", "")
    return "| %s | %s | [[%s]] |" % (title, summary, rel)


def build(root):
    pages = []
    for p in sorted(root.glob("pages/**/*.md")):
        rel = p.relative_to(root).as_posix()
        fm = frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        pages.append((rel, fm))

    out = ["# index", "", "index.py が pages/ の frontmatter から作る。手では書かない。", ""]
    by_type = {}
    for rel, fm in pages:
        by_type.setdefault(fm.get("type", ""), []).append((rel, fm))

    for type_, heading in SECTIONS:
        rows = sorted(by_type.get(type_, []), key=lambda x: x[1].get("title", x[0]))
        out.append("## %s" % heading)
        out.append("")
        if rows:
            out.append("| タイトル | summary | パス |")
            out.append("|---|---|---|")
            for rel, fm in rows:
                out.append(row(fm, rel))
        else:
            out.append("(まだ無い)")
        out.append("")

    out.append("## note")
    out.append("")
    sources = by_type.get("note", [])
    external = [x for x in sources if x[1].get("kind") == "external"]
    sources = [x for x in sources if x[1].get("kind") != "external"]
    by_kind = {}
    for rel, fm in sources:
        by_kind.setdefault(fm.get("kind", "other"), []).append((rel, fm))
    if sources:
        for kind in KIND_ORDER:
            rows = by_kind.get(kind, [])
            if not rows:
                continue
            rows.sort(key=lambda x: x[1].get("date", ""), reverse=True)
            out.append("### %s" % kind)
            out.append("")
            out.append("| タイトル | summary | パス |")
            out.append("|---|---|---|")
            for rel, fm in rows:
                out.append(row(fm, rel))
            out.append("")
        leftover_kinds = set(by_kind) - set(KIND_ORDER)
        for kind in sorted(leftover_kinds):
            rows = sorted(by_kind[kind], key=lambda x: x[1].get("date", ""), reverse=True)
            out.append("### %s" % kind)
            out.append("")
            out.append("| タイトル | summary | パス |")
            out.append("|---|---|---|")
            for rel, fm in rows:
                out.append(row(fm, rel))
            out.append("")
    else:
        out.append("(まだ無い)")
        out.append("")

    if external:
        out.append("## 参考資料")
        out.append("")
        out.append("| タイトル | summary | パス |")
        out.append("|---|---|---|")
        for rel, fm in sorted(external, key=lambda x: x[1].get("date", ""), reverse=True):
            out.append(row(fm, rel))
        out.append("")

    out.append("## synthesis")
    out.append("")
    rows = sorted(by_type.get("synthesis", []), key=lambda x: x[1].get("created", ""), reverse=True)
    if rows:
        out.append("| タイトル | summary | パス |")
        out.append("|---|---|---|")
        for rel, fm in rows:
            out.append(row(fm, rel))
    else:
        out.append("(まだ無い)")
    out.append("")

    return "\n".join(out).rstrip("\n") + "\n"


def main(argv):
    root = Path(__file__).resolve().parent.parent
    if "--root" in argv:
        i = argv.index("--root")
        root = Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
    text = build(root)
    if "--check" in argv:
        current = (root / "index.md").read_text(encoding="utf-8") if (root / "index.md").exists() else ""
        if current != text:
            print("index.py: index.md is stale (run: python3 tools/index.py)", file=sys.stderr)
            sys.exit(1)
        print("index.py: up to date")
        return
    (root / "index.md").write_text(text, encoding="utf-8")
    print("index.py: wrote index.md (%d pages)" % sum(
        1 for _ in root.glob("pages/**/*.md")))


if __name__ == "__main__":
    main(sys.argv[1:])
