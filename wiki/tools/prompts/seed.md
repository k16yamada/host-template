この wiki の語彙の種（`tools/state/vocab.tsv`）を作ってください。
ファイルは書かず、標準出力に `wiki/CLAUDE.md` の出力形式で書きます。
読み取り（Read / Grep / Glob）だけは使えます。**書き込みは出力形式だけで行います。**
前置き・説明文・コードフェンスは一切出力しません。最初の行が `=== FILE` で始まります。

## 材料

`tools/state/raw_manifest.tsv` と `pages/overview.md`、および `raw/repo/`・各子リポジトリの `README.md` / `DESIGN.md` を Read で読んでください。

## 抽出する語彙

| type | 中身 | 表記の決め方 |
|---|---|---|
| entity | 本文に出てくる人物（公開の著者・本人。私人は役割で書く） | 原文の表記にそのまま揃える |
| concept | 手法・概念・仮説・課題 | 本文の言葉から短く付ける |
| project | プロダクト・コンポーネント・仕組み | 各リポジトリの README・DESIGN の言葉に揃える |
| experiment | ベンチ・検証・調査の実測単位 | 本文の言葉から短く付ける |

**非公開の私人は実名で entity に入れません**（個別面談・聞き取りの原文と非公開の実名は本人の vault だけで扱う）。

## 出力（`tools/state/vocab.tsv`、タブ区切りちょうど 4 列、ヘッダ行から）

```
type	表記	別名	定義
```

- 1 行 1 語彙。`別名` は `;` 区切り、無ければ `-`。
- 60〜150 行を目安に主要な語彙へ絞る。

=== FILE tools/state/vocab.tsv ===
type	表記	別名	定義
(...)
=== APPEND log.md ===
## [<今日 YYYY-MM-DD HH:MM>] seed | vocab.tsv | <行数>
=== END ===
