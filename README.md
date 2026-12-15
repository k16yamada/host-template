# {{HOST_NAME}}

`k16yamada/host-template` から立ち上げる `*-host` 司令塔リポジトリのテンプレートです。
実装リポジトリ本体は直下（`.gitignore` 対象）に並べてクローンし、このホストリポジトリで意思決定ルール（`AGENTS.md`）、保護フック（`tools/hooks/`）、スキル資産（`.agents/skills/`）、LLM wiki（`wiki/`）を横断管理します。

## 新規ホストの立ち上げ方

```sh
# 1. テンプレートから Private リポジトリを作成してクローン
gh repo create k16yamada/<project>-host --template k16yamada/host-template --private --clone
cd <project>-host

# 2. モジュラー初期化（対話モード）
bash scripts/init-host.sh
```

非対話（フラグ指定）でも初期化できます:

```sh
# 例 A: フル装備（LLM wiki + 保護フック + デザインゲート & デザイン系スキル + 日本語推敲 + 子リポ登録）
bash scripts/init-host.sh \
  --name acme-host \
  --with-wiki --with-hooks --with-design --with-docs-jp \
  --repos "acme-design,acme-web,acme-api" \
  --design-repos "acme-design,acme-web"

# 例 B: private-host 相当の軽量構成（wiki なし・フックなし・コア 3 スキルのみ）
bash scripts/init-host.sh \
  --name sandbox-host \
  --no-wiki --no-hooks --no-design

# 3. 初期化結果をコミットして push
git add -A && git commit -m "chore: initialize <project>-host from host-template" && git push
```

## 同梱構成

| パス | 種別 | 役割 |
|---|---|---|
| `AGENTS.md` / `CLAUDE.md` | 必須コア | 意思決定原則・PR 駆動ゲート・データ境界・HDD 保護/Orca 安定稼働ルール |
| `host.config.json` | 必須コア | ホスト名・有効モジュール・子リポ・デザイン系リポ・vault パスの正本 |
| `.agents/skills/` + `skills-lock.json` | 必須コア | `innerface-host` 継承の 29 スキル（開発・調査＋デザイン系一式）。`init-host.sh` が `.claude/skills/` リンクを生成 |
| `scripts/init-host.sh` | 初期化 | モジュール ON/OFF・プレースホルダ置換・`.claude/settings.local.json` 生成・任意スキル導入 |
| `wiki/` | 選択（`--with-wiki`） | Karpathy 3 層 LLM wiki（`CLAUDE.md`・`pages/overview.md`・`tools/{sync,ingest,hubs,index,lint,query,update}`） |
| `tools/hooks/` + `.agents/hooks.json` | 選択（`--with-hooks`） | `harness_guard.py`（メモリ書込禁止・`work/assumptions.md` マージ抑止・SessionStart 方針注入）＋単体テスト |

## よく使うコマンド

```sh
# フックの単体テスト（--with-hooks 時）
python3 -B -m unittest tools/hooks/test_harness_guard.py

# LLM wiki の整合性チェック・索引再生成（--with-wiki 時）
python3 -B wiki/tools/lint.py
python3 -B wiki/tools/hubs.py && python3 -B wiki/tools/index.py
bash wiki/tools/update.sh --src "$(pwd)"

# スキル追加
npx skills add <配布元> -a universal claude-code -s '*' -y
```
