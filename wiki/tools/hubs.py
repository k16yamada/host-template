#!/usr/bin/env python3
"""pages の wikilink が指す人物・概念・仕組み・実験のハブページを機械生成する。

    python3 tools/hubs.py [--root DIR] [--dry-run] [--selftest]

対象は pages/{entities,concepts,projects,experiments}/ を指すリンクだけ。
無ければ frontmatter ごと作り、あれば「## 言及しているページ」節だけ作り直す
(旧名「## 言及しているソース」の節も同じ節として置き換える。他の節は wiki の外から
指されている例外ハブの本文として残す)。既存のハブは言及が 0 件でも空の節にする。
summary が空・「ハブ(」・「言及しているソースの一覧」で始まるものは「ハブ(言及 N 件)」に書き直す。
pages/ 配下の wikilink からハブページの「言及しているページ」節を機械生成する。
"""
import re
import sys
from datetime import date
from pathlib import Path

LINK = re.compile(r"\[\[([^\]\n]+)\]\]")
TITLE = re.compile(r"^title:\s*(.+?)\s*$", re.M)
SECTION = "## 言及しているページ"
HEADS = (SECTION, "## 言及しているソース")  # 旧名の節も同じ節として扱う
SUMMARY = re.compile(r"^summary:[ \t]*(.*)$", re.M)
DIRS = {
    "pages/entities/": "entity",
    "pages/concepts/": "concept",
    "pages/projects/": "project",
    "pages/experiments/": "experiment",
}


def title_of(text, fallback):
    m = TITLE.search(text)
    return (m.group(1).strip().strip("'\"") if m else "") or fallback


def split(text):
    """(言及節を全部除いた行, 最初の言及節があった位置 or None)。"""
    out, pos, skip = [], None, False
    for l in text.splitlines(True):
        if l.startswith("## "):
            skip = l.strip() in HEADS
            if skip and pos is None:
                pos = len(out)
        if not skip:
            out.append(l)
    return out, pos


def drop_section(text):
    """言及節を除いた本文。この節は hubs.py 自身の出力なので、
    数えると A の節が B を挙げ → B の節が A を挙げ → … と実行のたびに入れ替わる。"""
    return "".join(split(text)[0])


def set_summary(text, n):
    """frontmatter の summary が機械の文言か空なら「ハブ(言及 N 件)」にする。他は触らない。"""
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---\n", 3)
    if end < 0:
        return text
    fm, new = text[:end + 1], "summary: ハブ(言及 %d 件)" % n
    m = SUMMARY.search(fm)
    if m is None:
        return fm + new + "\n" + text[end + 1:]
    v = m.group(1).strip().strip("'\"")
    if v and not v.startswith(("ハブ(", "言及しているソースの一覧")):
        return text
    return fm[:m.start()] + new + fm[m.end():] + text[end + 1:]


def collect(root):
    """({ハブの相対パス: [(参照元, 参照元の題)]}, ハブ以外で実体の無いリンク) を返す。"""
    hubs, broken = {}, set()
    for p in sorted(root.glob("pages/**/*.md")):
        text = drop_section(p.read_text(encoding="utf-8", errors="replace"))
        src, src_title = p.relative_to(root).as_posix(), None
        seen = set()
        for m in LINK.finditer(text):
            t = m.group(1).split("|")[0].split("#")[0].strip()
            if not t:
                continue
            t = t if t.endswith(".md") else t + ".md"
            if not any(t.startswith(d) for d in DIRS):
                if not (root / t).is_file():
                    broken.add("%s -> %s" % (src, t))
                continue
            if t in seen:
                continue
            seen.add(t)
            if src_title is None:
                src_title = title_of(text, p.stem)
            hubs.setdefault(t, []).append((src, src_title))
    return hubs, broken


def section(refs):
    items = ["- [[%s]] — %s" % r for r in sorted(set(refs))]
    return SECTION + "\n" + ("\n" + "\n".join(items) + "\n" if items else "")


def page(rel, name, refs):
    """新しいハブの全文(frontmatter + 見出し + 言及節)。"""
    kind = next(k for d, k in DIRS.items() if rel.startswith(d))
    today = date.today().isoformat()
    return (
        "---\ntitle: %s\ntype: %s\nsummary: ハブ(言及 %d 件)\norigin: derived\nsources: []\n"
        "status: active\ncreated: %s\nupdated: %s\n---\n\n# %s\n\n%s"
        % (name, kind, len(set(refs)), today, today, name, section(refs))
    )


def rewrite(text, refs):
    """既存ハブの言及節(旧名も含め全部)を新名の節 1 つに差し替え、summary を直す。無ければ末尾に足す。"""
    out, pos = split(text)
    if pos is None:
        body = "".join(out).rstrip("\n") + "\n\n" + section(refs)
    else:
        tail = "".join(out[pos:])
        body = "".join(out[:pos]) + section(refs) + ("\n" + tail if tail else "")
    return set_summary(body, len(set(refs)))


def run(root, dry):
    hubs, broken = collect(root)
    for d in DIRS:  # 言及が 0 件になった既存ハブも空の節にする(ページは消さない)
        for p in root.glob(d + "*.md"):
            hubs.setdefault(p.relative_to(root).as_posix(), [])
    created, updated = 0, 0
    for rel, refs in sorted(hubs.items()):
        name = Path(rel).stem
        target = root / rel
        if target.exists():
            body = rewrite(target.read_text(encoding="utf-8"), refs)
            updated += 1
        else:
            body = page(rel, name, refs)
            created += 1
        if dry:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    for b in sorted(broken):
        print("warn: ハブ以外の壊れたリンク %s" % b, file=sys.stderr)
    print("hubs: created=%d updated=%d" % (created, updated))
    return sorted(root / rel for rel, refs in hubs.items() if refs)


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "pages" / "notes").mkdir(parents=True)
        (root / "pages/notes/a.md").write_text(
            "---\ntitle: メモ A\n---\n[[pages/entities/山田]] [[pages/entities/山田.md]]\n"
            "[[pages/concepts/rf-clip.md|RF-CLIP]] [[pages/notes/none.md]]\n", encoding="utf-8")
        run(root, False)
        hub = (root / "pages/entities/山田.md").read_text(encoding="utf-8")
        assert "type: entity" in hub and hub.endswith("- [[pages/notes/a.md]] — メモ A\n"), hub
        assert "summary: ハブ(言及 1 件)\n" in hub, hub  # (a) summary が件数どおり
        assert (root / "pages/concepts/rf-clip.md").exists()
        # 2 回目: 人が足した節は残り、言及節だけ作り直される
        (root / "pages/entities/山田.md").write_text(
            hub.replace(SECTION, "## 属性\n\nホスト。\n\n" + SECTION), encoding="utf-8")
        run(root, False)
        hub2 = (root / "pages/entities/山田.md").read_text(encoding="utf-8")
        assert "ホスト。" in hub2 and hub2.count("- [[pages/notes/a.md]]") == 1, hub2
        # 言及節どうしのリンクは数えない(数えると実行のたびに 2 枚の節が入れ替わる)。2 回目は無変更
        (root / "pages/concepts/x.md").write_text("# x\n\n" + SECTION + "\n\n- [[pages/concepts/y.md]] — y\n",
                                                  encoding="utf-8")
        (root / "pages/concepts/y.md").write_text("# y\n\n[[pages/concepts/x.md]]\n", encoding="utf-8")
        run(root, False)
        snap = {p: p.read_text(encoding="utf-8") for p in root.glob("pages/**/*.md")}
        assert "[[pages/concepts/y.md]]" in snap[root / "pages/concepts/x.md"], snap
        assert snap[root / "pages/concepts/y.md"].endswith(SECTION + "\n"), snap  # x は y を言及節でしか挙げていない → 空の節
        run(root, False)
        assert snap == {p: p.read_text(encoding="utf-8") for p in root.glob("pages/**/*.md")}
        # (b) 旧名の節(新名と二重でも)は新名の節 1 つに置き換わる。(c) 長い summary は残る
        z = root / "pages/concepts/z.md"
        z.write_text("---\ntitle: z\nsummary: 人が書いた長い要約。\n---\n\n# z\n\n本文。\n\n"
                     "## 言及しているソース\n\n- [[pages/notes/old.md]] — old\n\n" + SECTION + "\n\n## 属性\n\nx\n",
                     encoding="utf-8")
        (root / "pages/notes/b.md").write_text("---\ntitle: B\n---\n[[pages/concepts/z.md]]\n", encoding="utf-8")
        run(root, False)
        zt = z.read_text(encoding="utf-8")
        assert "言及しているソース" not in zt and zt.count(SECTION) == 1 and "old.md" not in zt, zt
        assert "- [[pages/notes/b.md]] — B\n" in zt and "本文。" in zt and "## 属性" in zt, zt
        assert "summary: 人が書いた長い要約。\n" in zt, zt
    print("selftest ok")


if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--selftest" in argv:
        selftest()
    else:
        r = Path(argv[argv.index("--root") + 1]).resolve() if "--root" in argv \
            else Path(__file__).resolve().parent.parent
        run(r, "--dry-run" in argv)
