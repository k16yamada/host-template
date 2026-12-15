#!/usr/bin/env python3
"""claude -p の標準出力(複数ファイル形式)を wiki 配下のファイルに書き込む。

    === FILE pages/notes/foo.md ===
    (全文)
    === APPEND log.md ===
    ## [2026-09-16 21:00] ingest | raw/... | sha=...
    === END ===

wiki 配下の許可パスのみへ書き込む適用スクリプト。
"""
import os
import posixpath
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

MARK = re.compile(r"^=== (FILE|APPEND) (.+?) ===$")
END = "=== END ==="
WRITABLE_TOP = ("pages/", "tools/state/")
WRITABLE_EXACT = ("index.md", "log.md")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def normalize_path(raw: str) -> str:
    """\\ を / に、各要素を NFC 正規化してから posixpath.normpath する。"""
    parts = raw.replace("\\", "/").split("/")
    return posixpath.normpath("/".join(nfc(p) for p in parts)) if raw else ""


def parse(text):
    """(kind, path, [body lines]) のリストを返す。マーカー以外の前置きは捨てる。"""
    blocks, ended = [], False
    for line in text.splitlines():
        bare = line.rstrip()
        if bare == END:
            ended = True
            break
        m = MARK.match(bare)
        if m:
            blocks.append((m.group(1), m.group(2).strip(), []))
        elif blocks:
            blocks[-1][2].append(line)
    if blocks and not ended:
        print("warn: === END === が無い。最後のブロックまでを有効とする", file=sys.stderr)
    return blocks


def check(root, blocks):
    """拒否理由のリストを返す。空なら全ブロック書いてよい。"""
    errors = []
    for kind, raw, _ in blocks:
        n = normalize_path(raw)
        why = None
        if not n or raw.startswith("/") or n == ".." or n.startswith("../"):
            why = "絶対パスまたは root の外"
        elif not (n in WRITABLE_EXACT or n.startswith(WRITABLE_TOP)):
            why = "書き込み許可先の外(pages/ index.md log.md tools/state/ のみ)"
        if why:
            errors.append("reject: === %s %s === : %s" % (kind, raw, why))
    return errors


def write(root, blocks, dry_run):
    """検証済みブロックを書き、報告行のリストを返す。"""
    msgs = []
    for kind, raw, lines in blocks:
        n = normalize_path(raw)
        target = root / n
        body = "".join(line + "\n" for line in lines)
        if kind == "FILE":
            msgs.append("wrote %s (%d lines)" % (n, len(lines)))
            if dry_run:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".apply-")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(body)
            os.chmod(tmp, 0o644)  # mkstemp は 0600
            os.replace(tmp, target)  # 同一ディレクトリの tmp -> cross-device link を避ける
        else:
            msgs.append("appended %s (+%d lines)" % (n, len(lines)))
            if dry_run:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            old = target.read_text(encoding="utf-8") if target.exists() else ""
            head = "\n" if old and not old.endswith("\n") else ""
            # ponytail: ロック無し。1 回の write で追記するので並列 APPEND は行が混ざらない。
            # 末尾改行の判定だけは競合しうる。壊れたら flock に上げる。
            with open(target, "a", encoding="utf-8") as f:
                f.write(head + body)
    return msgs


def selftest():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "log.md").write_text("x", encoding="utf-8")  # 末尾改行なし
        blocks = parse(
            "前置き\n=== FILE pages/notes/t.md ===\nhello\n=== 見出し ===\n"
            "=== APPEND index.md ===\n| a |\n=== APPEND log.md ===\n## x\n=== END ===\nゴミ\n"
        )
        assert [b[:2] for b in blocks] == [
            ("FILE", "pages/notes/t.md"), ("APPEND", "index.md"), ("APPEND", "log.md")
        ], blocks
        assert blocks[0][2] == ["hello", "=== 見出し ==="], blocks[0]  # 本文中の === は壊さない
        assert check(root, blocks) == []
        write(root, blocks, False)  # 正常系
        assert (root / "pages/notes/t.md").read_text(encoding="utf-8") == "hello\n=== 見出し ===\n"
        assert (root / "index.md").read_text(encoding="utf-8") == "| a |\n"
        assert (root / "log.md").read_text(encoding="utf-8") == "x\n## x\n"  # 改行を足して追記

        # raw/ は拒否。main を通して exit 2 と「何も書かない」を確かめる
        bad = root / "bad.txt"
        bad.write_text(
            "=== FILE pages/ok.md ===\na\n=== FILE raw/host/x.md ===\nb\n=== END ===\n",
            encoding="utf-8",
        )
        try:
            main(["--root", str(root), str(bad)])
            raise AssertionError("exit 2 のはず")
        except SystemExit as e:
            assert e.code == 2, e.code
        assert not (root / "pages/ok.md").exists()  # 同じ入力の他ブロックも書かれない

        assert len(check(root, parse("=== FILE ../x.md ===\nz\n=== END ===\n"))) == 1
        assert len(check(root, parse("=== FILE tools/prompts/x.md ===\nz\n=== END ===\n"))) == 1

        tail = parse("=== FILE pages/tail.md ===\nlast\n")  # END 無し
        assert check(root, tail) == [] and tail[0][2] == ["last"]
        write(root, tail, False)
        assert (root / "pages/tail.md").read_text(encoding="utf-8") == "last\n"

        # NFC 正規化: NFD で来たパスも同じファイルに書く
        nfd_path = unicodedata.normalize("NFD", "pages/notes/ガイド.md")
        write(root, parse("=== FILE %s ===\nnfd\n=== END ===\n" % nfd_path), False)
        assert (root / unicodedata.normalize("NFC", "pages/notes/ガイド.md")).exists()
        print("selftest ok")


def main(argv):
    if "--selftest" in argv:
        return selftest()
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    root = Path(__file__).resolve().parent.parent
    if "--root" in argv:
        i = argv.index("--root")
        root = Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
    text = Path(argv[0]).read_text(encoding="utf-8") if argv else sys.stdin.buffer.read().decode("utf-8")
    blocks = parse(text)
    if not blocks:
        print("warn: ブロックが 1 つも無い(入力は前置きだけ)", file=sys.stderr)
    errors = check(root, blocks)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(2)
    for m in write(root, blocks, dry):
        print(m, file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
