# pf-occupation-compare

job tag（職業情報提供サイト）の数値データを使い、2つの職業のスキル・興味などを比較する Streamlit アプリです（ポートフォリオ）。

**公開中のアプリ:** https://pf-occupation-compare-fmpxkzupsaqlbswvxl5jxx.streamlit.app/

本アプリは個人が作成したもので、厚生労働省および労働政策研究・研修機構（JILPT）とは関係ありません。

## 構成

```text
app.py                 画面（Streamlit）
calc.py                類似度などの計算ロジック
scripts/prepare_data.py  元データ → 加工済み CSV の整形
data/raw/              job tag の元データ（Git 管理外）
data/processed/        アプリが読む加工済み CSV
tests/                 pytest
.streamlit/config.toml テーマ設定
```

## 起動方法

[uv](https://docs.astral.sh/uv/) が必要です。

```sh
uv sync
uv run streamlit run app.py
```

## データの準備

1. job tag のダウンロードページ（https://shigoto.mhlw.go.jp/User/download）から「簡易版数値系ダウンロードデータ」の CSV（`IPD_DL_numeric_<バージョン>.csv`）を取得し、`data/raw/` に置く（`IPD_DL_numeric_*.csv` は1つだけにする）
2. `uv run python scripts/prepare_data.py --downloaded <ダウンロードした日（例: 2026-12-10）>` を実行する

`data/processed/` に次のファイルが出力されます。

| ファイル | 内容 |
| --- | --- |
| `occupations.csv` | 職業の一覧（`occupation_id` = 収録番号、`name` = 職業名） |
| `scores.csv` | 職業ごとのスキル・知識・興味・仕事価値観の数値（縦持ち）。`not_relevant` は元データの「無関係フラグ」 |
| `source.json` | 出典表示用のファイル名・バージョン・最終更新日 |

データを新しいバージョンに差し替えるときは、`data/raw/` の CSV を置き換えて 2 を再実行します。元データの CSV はリポジトリに含めず、加工済み（数値の抽出・形式変換）の CSV のみを含めています。

## 開発

```sh
uv run pytest
uv run ruff check .
uv run ruff format .
```

## 開発の進め方

実装は [Claude Code](https://claude.com/claude-code) と協働で行いました。各コミットの `Co-Authored-By` はそのためです。
作業の分担は次のとおりです。

- **自分で決めたこと:** 企画と画面の構成、使うデータ（job tag の簡易版）、類似度の計算方法の採否、レビューの指摘への対応方針、公開前の利用規約の確認
- **AI と進めたこと:** 実装、テスト、データの検証、方針を決めるための比較材料（計算方法ごとの結果の比較など）の作成

品質を確かめるために、次のことを行いました。

- **データの妥当性:** 各領域の尺度（0〜7、1〜5 など）を JILPT の公式資料で確認し、グラフの軸と説明に反映した
- **計算方法の検討:** 類似度は 3 つの方式を実データで比べ、似ている職業の顔ぶれを見て選んだ
  （差がつきにくい 1−RMSE → 項目の平均を引いたコサイン → 職業全体の水準も除いたコサイン）
- **レビュー:** 実装とは別のセッションでコードレビューを複数回行い、指摘ごとに対応するかを判断した
- **テスト:** 計算ロジックとデータ整形を pytest で検証した。期待値は手計算で求めた

## 出典

このアプリは、次のデータを加工して作成しています（job tag 利用規約 第9条の記載例に沿った表記）。

```text
独立行政法人労働政策研究・研修機構（JILPT）作成 職業情報データベース
簡易版数値系ダウンロードデータ ver.7.00（IPD_DL_numeric_7_00.csv、最終更新日 2026/2/10）
職業情報提供サイト（job tag）より 2026-12-10 にダウンロード
（https://shigoto.mhlw.go.jp/User/download）を加工して作成
```

- 加工の内容: スキル・知識・興味・仕事価値観の数値の抽出、縦持ちへの変換、類似度の計算（計算方法はアプリ内の「計算方法」を参照）
- 職業情報データベースの著作権は JILPT に帰属します（利用規約 第6条）。
- 元データの CSV はリポジトリに含めず、加工済みの CSV（`data/processed/`）のみを含めています。元データの入手方法は「データの準備」を参照してください。
- データを差し替えた場合、アプリ画面下部の出典表示は `source.json` から自動で更新されます。この README の表記は手で更新してください。

各領域の尺度（スキル 0〜7、知識 0〜5、興味・仕事価値観 1〜5）は、次の資料で確認しました。

- JILPT 資料シリーズ No.260（p.25、p.51）: https://www.jil.go.jp/institute/siryo/2022/documents/0260.pdf
- JILPT 資料シリーズ No.310（p.62〜66）: https://www.jil.go.jp/institute/siryo/2026/documents/0310.pdf
