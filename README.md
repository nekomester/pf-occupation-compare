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

1. job tag のダウンロードページ（https://shigoto.mhlw.go.jp/User/download）から数値系ダウンロードデータを取得し、`data/raw/` に置く
2. `uv run python scripts/prepare_data.py` で `data/processed/` に CSV を出力する

元データは再配布せず、加工済みの CSV のみをリポジトリに含めます。

## 開発

```sh
uv run pytest
uv run ruff check .
uv run ruff format .
```

## 出典

（データ取得後に、job tag 利用規約 第9条に沿ってファイル名・バージョン・ダウンロード日を記載）
