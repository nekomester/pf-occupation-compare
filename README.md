# pf-occupation-compare

job tag（職業情報提供サイト）の数値データを使い、2つの職業のスキル・興味などを比較する Streamlit アプリです（ポートフォリオ）。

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

データを新しいバージョンに差し替えるときは、`data/raw/` の CSV を置き換えて 2 を再実行します。元データは再配布せず、加工済みの CSV のみをリポジトリに含めます。

## 開発

```sh
uv run pytest
uv run ruff check .
uv run ruff format .
```

## 出典

（データ取得後に、job tag 利用規約 第9条に沿ってファイル名・バージョン・ダウンロード日を記載）
