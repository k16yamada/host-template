# {{HOST_NAME}}

`{{HOST_NAME}}` の横断ルール・意思決定・スキル資産を置くホストリポジトリ。実装リポジトリ本体は直下（`.gitignore` 対象）に並べてクローンする。

## データと外への操作

- 資格情報（`.env*`、API キー、トークン）は読まない・外に出さない・コミットしない。
- 研究参加者の生データ・個別面談や聞き取りの原文・非公開の実名はホストリポジトリに置かず、本人の vault だけで扱う。
- `data/`・`.env*`・`.claude/`・`*.local.md`・`work/assumptions.md` はコミットしない（`.gitignore` 済み）。
- メール・Slack・LINE 等の外部送信は下書きまで。送るのは「送って」と言われたときだけ。

## 意思決定の原則

何かを決める必要が生じたとき:

- **事前からの情報（会話での指示・リポジトリの内容・既存ドキュメント・確立された慣習）で判断できる場合は、自分で判断して進める。**
- **判断材料がない場合は、勝手に決めずに山田に判断を仰ぐ。** 特にスケジュール・ルール・チーム運営・新しい概念や構造の導入は、指定がなければ山田の裁量事項。成果物に「決定事項」のように埋め込まず、確認事項（質問、または PR のレビュー観点）として明示的に示す。
<!-- MODULE:WIKI:START -->

### 4 層意思決定（LLM wiki 運用時）

- 作業は **ハイハイ（`wiki/pages/overview.md`）→ ハイ（方針・構成）→ ミッド（調査・実装方針）→ ボトム（実作業）** の順に上から確定させる。
- ハイハイと矛盾を見つけたら作業を止め、ハイハイとハイのどちらを直すか山田と議論する。
- ハイでは、既存の記録や山田の発言から引ける推論の確認と、山田の案の整理・抜け漏れレビュー・求められた反論だけを行う。記録にない新しい方針は提示しない。
- ミッドでは、ベストプラクティスを踏まえた統合・レビュー・対案まで出してよい。
- ボトムで暗黙に置いた前提と判断は `work/assumptions.md` に書く。完了時に上の層との矛盾を確認したうえで、残す分だけ wiki へ移し、`work/assumptions.md` を削除する。
<!-- MODULE:WIKI:END -->

## PR 駆動の議論

アイデア・設計の壁打ちも含め、まとまった検討は draft PR に起こす。セッションの文字列で議論を終わらせない（PR そのものが意思決定の文書になる）。

- **結論を diff に、論点を PR 本文に**。捨てた案とその理由は PR 本文へ書き、doc に書き写さない。新しい doc を起こすのは、結論そのものが後から参照される知識になるときだけ。
- コードを変える PR のゲート順序: draft PR（本文に `## 用語` 節）→ ② `/code-review`（コードを含む PR のみ）→ ③ 山田の一次チェック（ラベル `needs-author-check` + `要チェック:` の 1 行通知）→ ④ 敵対的レビュー（最大 2 ラウンド）→ ⑤ 山田の指示で `gh pr ready` → ⑥ 承認でマージ。wiki や文書だけの PR は、この順を踏まなくてよい。
- 敵対的レビューの使い分け: セキュリティ・認証・データ管理の変更には Fable（`effort: high`）を使い、UI レベルの監査やその他の開発変更には Opus を使う（UI レベルの監査には Fable を使わない）。
- **テスト最小化とレビュー重複禁止**: 文言・表記変更など狭スコープの変更では不要なフル E2E や全量再実行を避け、影響範囲の最小検証だけで完結させる。レビューワーカーによるテストの重複再実行は禁止し、差分精読と静的確認のみに絞る。
<!-- MODULE:DESIGN:START -->

## デザイン成果物のレビューゲート

- UI モック・LP・ポスター・スライド・動画・ブランドガイド等のデザイン成果物は、**敵対的レビューを掛ける前に必ず最短のラフを山田へ先出し**する（動画は静止画ではなく再生可能な軽量ラフ MP4 を先に焼いて提示）。
- 提示時点から **15 分以内に反応があれば敵対的レビュー前に即修正**し、**15 分反応がなければ自動で敵対的レビュー＆ブラッシュアップへ進む**。
- 納品・PR 提出前には必ず **① 独立 Claude Opus 批評ワーカーによる専用スキル（`impeccable` `critique` ＋ `unslop-anything` `review`）目視敵対的レビュー→修正（最大 2 ラウンド）→ ② Gemini（Antigravity）オーナーによる最終目視チェック** の 2 段階ゲートを通す（UI・デザイン監査に Fable 不使用。1〜2 枚の文言微調整など狭スコープ修正は重い敵対的レビューを省く）。
- コード・HTML/CSS・テスト等の実装編集は Claude ワーカーへ委任し、Gemini は設計・日本語 `yomiyasu` 推敲・最終目視・進行管理に徹する。
- 人が見る日本語文書の推敲に `yomiyasu` を使うのは Gemini（Antigravity）実行時のみ。Claude / Fable のワーカーや内部レポートでは使わない。
<!-- MODULE:DESIGN:END -->

## リポジトリの役割

<!-- CHILD_REPOS:START -->
- `{{HOST_NAME}}`（ここ）: 横断ルール（`AGENTS.md`）、設定（`host.config.json`）、スキル（`.agents/skills/`）、フック・wiki。
- 実装・デザインの各子リポジトリはこのリポ直下にクローンする（`.gitignore` で除外）。子リポ内では各リポの `AGENTS.md`（無ければ `CLAUDE.md`）と `README.md` に従う。
<!-- CHILD_REPOS:END -->

## スキル

- 標準同梱（29 スキル、`innerface-host` 構成を継承）: 開発・調査系（`pstack` 選抜＋統合版 `engineering-principles`・`yomiyasu`・`imozuru`・`security-audit`）およびデザイン・UI 系（`emilkowalski/skills`＋統合版 `web-motion`・`impeccable`・`unslop-anything`・`landing-page-design`・`logo-design`・`filming-software`）。
- 実体は `.agents/skills/`、ローカルの `.claude/skills/`（`.gitignore` 対象）はそこへのシンボリックリンク、配布元は `skills-lock.json`。
- 配布元から分けて手元で調整・統合した 4 スキル（`imozuru`・`web-motion`・`engineering-principles`・`filming-software`）は `skills-lock.json` から外して管理する。
- スキルを足すときは `npx skills add <配布元> -a universal claude-code -s '*' -y`。

## 記録・vault

- 覚えておくこと（決まり・教訓・置き場・環境設定）は **エージェントのメモリ（`~/.claude/projects/*/memory` や `MEMORY.md` 等）には書かない**。
<!-- MODULE:WIKI:START -->
- このプロジェクト固有の知識は `wiki/`（規約は `wiki/CLAUDE.md`）へ書き、個人横断の記録は vault（`{{VAULT_PATH}}`）へ置く。
<!-- MODULE:WIKI:END -->
- vault は全体の `~/.claude/CLAUDE.md` の規則に従い、`.claude/settings.local.json` の `additionalDirectories`（`{{VAULT_PATH}}`）から読む。
<!-- MODULE:HOOKS:START -->

## 保護フック

- `.agents/hooks.json`（Antigravity）と `.claude/settings.local.json`（Claude Code）から `tools/hooks/harness_guard.py` を呼び出し、以下を機械強制する（設定正本は `host.config.json`）:
  - SessionStart 時のハイハイ方針（`wiki/pages/overview.md`）および有効モジュール（デザインゲート等）の注入
  - エージェントのメモリ領域への書き込みブロック（deny）
  - `work/assumptions.md` 残存時の `gh pr ready` / `gh pr merge` / `git merge` のブロック（deny）
  - `gh issue create`・スライド出力（`render.py`）・デザイン系子リポの PR マージ前の確認（force_ask）
<!-- MODULE:HOOKS:END -->

## HDD 保護・Orca 安定稼働ルール（必須遵守）

この環境の WSL2 (`ext4.vhdx`) および Docker (`docker_data.vhdx`) は D ドライブ（5400rpm SMR HDD）上に配置されている。ランダム I/O の集中は Orca (`orcad`) のイベントループ停止・切断・WSL 再起動を引き起こすため、全エージェント・ワーカーは以下を厳守する。

- **重 I/O ジョブの同時実行上限は 1 本**: Docker 実行（学習・評価・ビルド）、大量データ転送（`rsync`/`scp`/`tar`）、大規模ビルド等の重 I/O ジョブを並列起動しない。開始前に `/proc/diskstats`（`sdc`/`sdd` の `inflight` および 2 秒間の `io_ms`）を確認し、I/O 使用率 70% 超または `inflight >= 4` なら延期して報告する。バックグラウンドのデータ処理・評価・展開は `ionice -c 3 nice -n 19` で実行する。
- **Docker 運用**: GPU/VRAM 空き確認や死活監視に `docker run` を定期実行しない（ホストの `nvidia-smi` や軽量な `docker info` を使う）。`docker info` 失敗時のリトライ連打を禁止し、WSL 起動・再起動から 3 分以内（コールドキャッシュ時）の Docker 評価・大規模スキャンを避ける。
- **ワークツリー・Git・セッション肥大化の防止**: 完了・マージした worktree は即削除し、1 リポジトリあたりの残存 worktree は目安 **5 個以下** に保つ。`ckpt/`・`data/`・`node_modules/`・`.git/`・`~/.orca/` 等への除外指定なし `find` / `du` / `rg` / `grep -r` を禁止する。同一セッションが数百ターン超に長大化したら要約引き継ぎで新セッション切替を提案する。
- **異常検知時のサーキットブレーカー**: `git` コマンドが 10 秒以上かかる、`orchestration` / `gh` タイムアウト、または `D` 状態プロセスの継続を検知したら、新規ワーカー起動・並列ツール実行を即止め、`/proc/diskstats` と上位 I/O プロセスを報告する。
