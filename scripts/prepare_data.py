"""data/raw/ の job tag 元データを整形し、data/processed/ に CSV を出力する。

実行: uv run python scripts/prepare_data.py
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"


def main() -> None:
    raise NotImplementedError("元データの形式を確認してから実装する")


if __name__ == "__main__":
    main()
