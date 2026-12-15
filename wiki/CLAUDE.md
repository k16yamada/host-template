# wiki/CLAUDE.md — この wiki の規約（AI 向け）

この文書は AI への指示である。`wiki/` 配下で作業する前に全文を読むこと。

## 1. この wiki とは

Karpathy の LLM wiki（raw / pages / schema の 3 層）を `{{HOST_NAME}}` に置いたものである。
**人間は情報源の選定と問いを担い、AI がそれ以外（読解・整理・統合・索引・保守）を担う。**

| 層 | 中身 | 置き場 |
|---|---|---|
| raw | 人間が選んだ不変の原文 | `raw/`（PJ の資料は git。子リポからの複写はローカルのみ） |
| pages | AI が書いて保守する知識 | `pages/` |
| schema | AI への規約 | この `CLAUDE.md`、`tools/prompts/` |

## 2. ディレクトリと規則

```
wiki/
  CLAUDE.md   この規約（schema）
  index.md    目録。tools/index.py が frontmatter から機械生成する。LLM は書かない
  log.md      追記専用のログ
  raw/        tools/sync.py が収集する。AI は読むだけ
    repo/ papers/ reference/   git 管理
    inbox/                     許可サブフォルダ（decisions・decks・ideas・research・external）のみ git 管理
  pages/      AI 所有。commit する
    notes/       原文 1 本 = 要約ノート 1 本（type: note）
    entities/    人物（type: entity）
    concepts/    概念・仮説（type: concept）
    projects/    プロダクト・仕組み（type: project）
    experiments/ 実測・検証（type: experiment）
    synthesis/   query の答え・lint --llm の結果（type: synthesis）
    overview.md  全体の概観（type: overview、ハイハイレイヤー）
  tools/      sync.py apply.py seed.sh ingest.sh hubs.py query.sh lint.py index.py update.sh prompts/ state/
```

- `raw/` は AI が書き換えない。誤りを見つけたら `pages/` 側に「未確認」「原文の誤り（推測）」として書く。
- パスはすべて Unicode NFC に正規化し、空白は `_` に置換する。
- 個別面談・聞き取りの原文と非公開の実名はホストリポジトリに置かず、本人の vault だけで扱う。
- 事実の主張には `[[raw/...]]` か `[[pages/notes/...]]` と `> 原文引用` を付ける。
- 文体は「である調」、比喩・修辞は使わず、数値と固有名詞で書く。

## 3. pages の frontmatter（全 type 共通、必須）

```yaml
---
title: <日本語の題>
type: note|entity|concept|project|experiment|synthesis|overview
summary: <1 行要約。index.md はこれを使う>
origin: human|ai|derived
sources: [raw/... か pages/notes/...]
status: active|stale|rejected
created: YYYY-MM-DD
updated: YYYY-MM-DD
---
```

## 4. 操作コマンド

| 操作 | コマンド |
|---|---|
| sync | `python3 wiki/tools/sync.py --src "$(pwd)"` |
| seed | `bash wiki/tools/seed.sh` |
| ingest | `bash wiki/tools/ingest.sh <raw> [--force]` |
| hubs | `python3 wiki/tools/hubs.py` |
| index | `python3 wiki/tools/index.py` |
| query | `bash wiki/tools/query.sh "<問い>" [--print]` |
| lint | `python3 wiki/tools/lint.py [--llm]` |
| update | `bash wiki/tools/update.sh --src "$(pwd)"` |

- `claude` 呼び出し時は `--model` を明示する（**Fable は使わない**）。
- Obsidian で `wiki/` を vault として開いて閲覧できる（`.obsidian/` は `.gitignore` 済み）。
