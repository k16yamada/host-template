#!/usr/bin/env python3
"""ホストリポジトリ配下の原文を wiki/raw/ へ同期し raw_manifest.tsv を更新する（モデル不使用・冪等）。

    python3 wiki/tools/sync.py --src /path/to/<project>-host [--root DIR] [--dry-run]

収集対象:
  1. host      : wiki/raw/repo/**/*.md
  2. reference : docs/reference/**/*.{md,html,pdf}
  3. child     : host.config.json の childRepos に登録された直下子リポの README.md / DESIGN.md / docs/**/*.md
  4. papers    : wiki/raw/papers/**/*.md
  5. inbox     : wiki/raw/inbox/**/*.{md,html,pdf,docx}（meetings/ や confidential/ は除外）
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

WIKI_ROOT = Path(__file__).resolve().parent.parent  # wiki/
ORIGIN_OVERRIDE: dict[str, str] = {}
INBOX_EXTS = {".md": "", ".html": "html", ".htm": "html", ".pdf": "pdf", ".docx": "docx"}
INBOX_KIND = {"research": "research", "external": "external", "decisions": "project-doc", "decks": "project-doc", "ideas": "project-doc"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", "out", "confidential", "meetings"}
MANIFEST_COLS = ("raw_path", "sha12", "origin", "kind", "date", "src_path", "aliases", "dropped_lines", "conv", "src_sha12")


@dataclass
class Entry:
    raw_rel: str
    abs_path: Path
    src_rel: str
    origin: str
    kind: str
    date: str
    convert: str = ""


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def clean_part(name: str) -> str:
    return nfc(name).replace(" ", "_").replace("\t", "_")


def clean_rel(rel: Path) -> Path:
    return Path(*[clean_part(p) for p in rel.parts])


def guess_date(name: str) -> str:
    for pat in (r"(\d{4})-(\d{2})-(\d{2})", r"(\d{4})(\d{2})(\d{2})(?!\d)", r"(\d{4})-(\d{2})(?!-|\d)"):
        m = re.search(pat, name)
        if m:
            return "-".join(m.groups())
    return ""


class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "br" or tag in self.BLOCK:
            self.chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.chunks.append("\n")

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.chunks.append(data)

    def text(self) -> str:
        lines = [line.strip() for line in "".join(self.chunks).splitlines()]
        out, blank = [], False
        for line in lines:
            if not line:
                if not blank and out:
                    out.append("")
                blank = True
            else:
                out.append(line)
                blank = False
        return "\n".join(out).strip() + "\n"


def html_to_text(path: Path) -> str:
    p = _HTMLText()
    p.feed(path.read_text(encoding="utf-8", errors="replace"))
    return p.text()


def convert_pdf(path: Path) -> tuple[str | None, str]:
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        return "\n\n".join(page.get_text("text") for page in doc), "pdf:pymupdf"
    except Exception:
        pass
    try:
        r = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True, timeout=30, check=True)
        return r.stdout, "pdf:pdftotext"
    except Exception:
        return None, "pdf"


def convert_docx(path: Path) -> tuple[str | None, str]:
    try:
        import docx  # type: ignore
        d = docx.Document(str(path))
        return "\n".join(p.text for p in d.paragraphs if p.text.strip()) + "\n", "docx:python-docx"
    except Exception:
        pass
    try:
        r = subprocess.run(["pandoc", "-t", "plain", str(path)], capture_output=True, text=True, timeout=30, check=True)
        return r.stdout, "docx:pandoc"
    except Exception:
        return None, "docx"


def _rel_posix(base: Path, p: Path) -> str:
    try:
        return p.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def collect_in_place(subdir: str, default_kind: str) -> list[Entry]:
    base = WIKI_ROOT / "raw" / subdir
    if not base.is_dir():
        return []
    out: list[Entry] = []
    for p in sorted(base.rglob("*.md")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(base).parts):
            continue
        rel = p.relative_to(base)
        origin = "ai" if (rel.parts and rel.parts[0] in ("ai-docs", "research")) else "human"
        out.append(Entry(
            raw_rel=str(Path(subdir) / clean_rel(rel)),
            abs_path=p,
            src_rel=_rel_posix(WIKI_ROOT.parent, p),
            origin=origin,
            kind="ai-doc" if origin == "ai" else default_kind,
            date=guess_date(p.name),
        ))
    return out


def collect_reference(src: Path) -> list[Entry]:
    ref_dir = src / "docs" / "reference"
    if not ref_dir.is_dir():
        return []
    out: list[Entry] = []
    for p in sorted(ref_dir.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(ref_dir).parts):
            continue
        conv = {".md": "", ".html": "html", ".htm": "html", ".pdf": "pdf"}.get(p.suffix.lower())
        if conv is None:
            continue
        trel = clean_rel(p.relative_to(ref_dir))
        if conv:
            trel = trel.with_suffix(".md")
        out.append(Entry(
            raw_rel=str(Path("reference") / trel),
            abs_path=p,
            src_rel=_rel_posix(src, p),
            origin="human",
            kind="external",
            date=guess_date(p.name),
            convert=conv,
        ))
    return out


def collect_child_repos(src: Path) -> list[Entry]:
    cfg_path = src / "host.config.json"
    if not cfg_path.is_file():
        return []
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    child_repos = cfg.get("childRepos") if isinstance(cfg.get("childRepos"), list) else []
    out: list[Entry] = []
    for name in child_repos:
        if not isinstance(name, str) or not name.strip():
            continue
        repo_dir = src / name.strip()
        if not repo_dir.is_dir():
            continue
        candidates: list[Path] = []
        for top in ("README.md", "DESIGN.md", "AGENTS.md"):
            tp = repo_dir / top
            if tp.is_file():
                candidates.append(tp)
        docs_dir = repo_dir / "docs"
        if docs_dir.is_dir():
            for p in sorted(docs_dir.rglob("*.md")):
                if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(docs_dir).parts):
                    candidates.append(p)
        for p in candidates:
            rel = p.relative_to(repo_dir)
            out.append(Entry(
                raw_rel=str(Path(clean_part(name.strip())) / clean_rel(rel)),
                abs_path=p,
                src_rel=_rel_posix(src, p),
                origin="human",
                kind="design-doc",
                date=guess_date(p.name),
            ))
    return out


def collect_inbox(src: Path) -> list[Entry]:
    inbox = src / "wiki" / "raw" / "inbox"
    if not inbox.is_dir():
        return []
    out: list[Entry] = []
    for p in sorted(inbox.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(inbox)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        conv = INBOX_EXTS.get(p.suffix.lower())
        if conv is None:
            continue
        trel = clean_rel(rel)
        if conv:
            trel = trel.with_suffix(".md")
        kind = INBOX_KIND.get(rel.parts[0], "other") if len(rel.parts) > 1 else "other"
        out.append(Entry(
            raw_rel=str(Path("inbox") / trel),
            abs_path=p,
            src_rel=_rel_posix(src, p),
            origin="ai" if kind == "research" else "human",
            kind=kind,
            date=guess_date(p.name),
            convert=conv,
        ))
    return out


def read_prev_manifest() -> dict:
    path = WIKI_ROOT / "tools" / "state" / "raw_manifest.tsv"
    if not path.is_file():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        r = dict(zip(MANIFEST_COLS, cols + ["-"] * (len(MANIFEST_COLS) - len(cols))))
        r["dropped_lines"] = int(r["dropped_lines"]) if r["dropped_lines"].isdigit() else 0
        r["conv"] = "" if r["conv"] == "-" else r["conv"]
        out[r["raw_path"]] = r
    return out


def dedupe_and_write(entries: list[Entry], dry_run: bool):
    prev = read_prev_manifest()
    seen_orig: dict[str, str] = {}
    used_targets: dict[str, str] = {}
    rows: dict[str, dict] = {}
    counts = {"written": 0, "dupe": 0, "conv_failed": 0, "reused": 0}
    for e in entries:
        raw_bytes = e.abs_path.read_bytes()
        orig_sha = hashlib.sha256(raw_bytes).hexdigest()[:12]
        if orig_sha in seen_orig:
            rows[orig_sha]["aliases"].append(e.src_rel)
            counts["dupe"] += 1
            continue
        raw_rel = e.raw_rel
        if raw_rel.lower() in used_targets:
            pp = PurePosixPath(raw_rel)
            raw_rel = str(pp.with_name(f"{pp.stem}__{orig_sha[:6]}{pp.suffix}"))
        used_targets[raw_rel.lower()] = orig_sha
        seen_orig[orig_sha] = raw_rel
        target = WIKI_ROOT / "raw" / raw_rel
        old = prev.get(f"raw/{raw_rel}")
        if (
            e.convert in ("pdf", "docx")
            and old
            and old["src_sha12"] in (orig_sha, "-")
            and not old["conv"].endswith("=failed")
            and target.is_file()
            and hashlib.sha256(target.read_bytes()).hexdigest()[:12] == old["sha12"]
        ):
            rows[orig_sha] = dict(
                old,
                origin=ORIGIN_OVERRIDE.get(PurePosixPath(raw_rel).name, e.origin),
                kind=e.kind,
                date=e.date,
                src_path=e.src_rel,
                aliases=[],
                src_sha12=orig_sha,
            )
            counts["written"] += 1
            counts["reused"] += 1
            continue
        if e.convert == "html":
            text, conv = html_to_text(e.abs_path), "html"
        elif e.convert == "pdf":
            text, conv = convert_pdf(e.abs_path)
        elif e.convert == "docx":
            text, conv = convert_docx(e.abs_path)
        else:
            text, conv = raw_bytes.decode("utf-8", errors="replace"), ""
        row = {
            "raw_path": f"raw/{raw_rel}",
            "sha12": orig_sha,
            "origin": ORIGIN_OVERRIDE.get(PurePosixPath(raw_rel).name, e.origin),
            "kind": e.kind,
            "date": e.date,
            "src_path": e.src_rel,
            "aliases": [],
            "dropped_lines": 0,
            "conv": conv,
            "src_sha12": orig_sha,
        }
        if text is None:
            row["conv"] = (conv or "") + "=failed"
            rows[orig_sha] = row
            counts["conv_failed"] += 1
            continue
        row["sha12"] = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        rows[orig_sha] = row
        if not dry_run and target.resolve() != e.abs_path.resolve():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        counts["written"] += 1
    return list(rows.values()), counts


def write_manifest(rows: list[dict], dry_run: bool):
    rows = sorted(rows, key=lambda r: r["raw_path"])
    lines = ["# " + "\t".join(MANIFEST_COLS)]
    for r in rows:
        lines.append("\t".join([
            r["raw_path"], r["sha12"], r["origin"], r["kind"], r["date"], r["src_path"],
            ";".join(sorted(r["aliases"])) or "-",
            str(r["dropped_lines"]), r["conv"] or "-", r["src_sha12"],
        ]))
    text = "\n".join(lines) + "\n"
    out = WIKI_ROOT / "tools" / "state" / "raw_manifest.tsv"
    if not dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    return out


def main(argv: list[str]):
    global WIKI_ROOT
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="ホストリポジトリの絶対パス")
    ap.add_argument("--root", help="wiki/ の絶対パス（省略時はこのスクリプトの親の親）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    src = Path(args.src).resolve()
    if not src.is_dir():
        sys.exit(f"sync: --src が無い: {src}")
    if args.root:
        WIKI_ROOT = Path(args.root).resolve()

    all_entries = (
        collect_in_place("repo", "project-doc")
        + collect_reference(src)
        + collect_child_repos(src)
        + collect_in_place("papers", "external")
        + collect_inbox(src)
    )
    rows, counts = dedupe_and_write(all_entries, args.dry_run)
    write_manifest(rows, args.dry_run)
    print(f"sync: 候補 {len(all_entries)} 本 / 書き出し {counts['written']} 本 / 重複除外 {counts['dupe']} 本 / 失敗 {counts['conv_failed']} 本")


if __name__ == "__main__":
    main(sys.argv[1:])
