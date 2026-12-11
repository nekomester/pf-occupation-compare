"""job tag の簡易版数値系ダウンロードデータを整形し、data/processed/ に出力する。

入力: data/raw/IPD_DL_numeric_*.csv（CP932、横持ち。1行=1職業）
出力:
  data/processed/occupations.csv  職業の一覧（収録番号、職業名）
  data/processed/scores.csv       職業 × 項目の数値（縦持ち）
  data/processed/source.json      出典表示用のファイル名・バージョン・最終更新日・ダウンロード日

実行: uv run python scripts/prepare_data.py --downloaded 2026-12-10 [元データのパス]
  --downloaded  job tag からダウンロードした日（出典表示に必要。利用規約 第9条）
"""

import argparse
import datetime as dt
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

ENCODING = "cp932"
ID_COL = "IPD_01_01_001"  # 収録番号
NAME_COL = "IPD_02_01_001"  # 職業名
FLAG_SUFFIX = "_無関係フラグ"

# IPD_ID の接頭辞 → 領域。並び順は画面での表示順。
DOMAINS = {
    "IPD_04_03_01_": "スキル",
    "IPD_04_04_01_": "知識",
    "IPD_04_01_": "興味",
    "IPD_04_02_": "仕事価値観",
}
# 無関係フラグがある領域: 値の接頭辞 → フラグの接頭辞
FLAG_PREFIXES = {
    "IPD_04_03_01_": "IPD_04_03_02_",
    "IPD_04_04_01_": "IPD_04_04_02_",
}


def find_raw_file(raw_dir: Path = RAW_DIR) -> Path:
    files = sorted(raw_dir.glob("IPD_DL_numeric_*.csv"))
    if len(files) != 1:
        raise FileNotFoundError(
            f"{raw_dir} に IPD_DL_numeric_*.csv がちょうど1つ必要です（見つかった数: {len(files)}）"
        )
    return files[0]


def read_raw(path: Path) -> tuple[pd.DataFrame, dict[str, str], list[list[str]]]:
    """元データを読み、(データ本体, IPD_ID→列名, ヘッダー前の説明行) を返す。

    データ本体の列名は IPD_ID。列名（項目名）は行が増減しても位置で探さず、
    「収録番号」の行と、その次の IPD_ID の行から決める。
    """
    rows = pd.read_csv(path, encoding=ENCODING, header=None, dtype=str, keep_default_na=False)
    rows = rows.to_numpy().tolist()
    header_idx = next(i for i, row in enumerate(rows) if "収録番号" in row)
    names, ids = rows[header_idx], rows[header_idx + 1]
    if ID_COL not in ids:
        raise ValueError(f"「収録番号」の次の行に {ID_COL} がありません: {path}")

    keep = [i for i, c in enumerate(ids) if c.startswith("IPD_")]
    body = pd.DataFrame(
        [[row[i] for i in keep] for row in rows[header_idx + 2 :]],
        columns=[ids[i] for i in keep],
    )
    body = body.replace("", pd.NA).dropna(how="all")
    labels = {ids[i]: names[i] for i in keep}
    return body, labels, rows[:header_idx]


def extract_source(path: Path, preamble: list[list[str]]) -> dict[str, str]:
    """ヘッダー前の説明行から、出典表示に使うバージョンと最終更新日を取り出す。"""
    cells = [c for row in preamble for c in row if c]
    version = next((m.group(1) for c in cells if (m := re.match(r"version\s+(\S+)", c))), "")
    title = next((c.strip("【】") for c in cells if "ダウンロードデータ" in c), "")
    # 最終更新日は「【最終更新日】」のすぐ下のセルにある
    updated = next(
        (
            preamble[r + 1][c]
            for r, row in enumerate(preamble[:-1])
            for c, cell in enumerate(row)
            if cell == "【最終更新日】"
        ),
        "",
    )
    return {"file": path.name, "title": title, "version": version, "last_updated": updated}


def build_occupations(body: pd.DataFrame) -> pd.DataFrame:
    occ = body[[ID_COL, NAME_COL]].rename(columns={ID_COL: "occupation_id", NAME_COL: "name"})
    occ["occupation_id"] = occ["occupation_id"].astype(int)
    if occ["occupation_id"].duplicated().any():
        raise ValueError("収録番号が重複しています")
    return occ.sort_values("occupation_id").reset_index(drop=True)


def build_scores(body: pd.DataFrame, labels: dict[str, str]) -> pd.DataFrame:
    """領域ごとの数値を縦持ちにする。値のない（未調査の）組み合わせは出力しない。

    職業ごとに、領域の項目が全部そろっているか全部ないかのどちらかであることを確かめる
    （一部だけ欠けると、calc.py の中心化と類似度で使う項目がずれるため）。

    列: occupation_id, domain, item_id, item, item_order, value, not_relevant
    not_relevant は無関係フラグ（スキル・知識のみ）。他の領域は False。
    """
    frames = []
    for prefix, domain in DOMAINS.items():
        cols = [c for c in body.columns if c.startswith(prefix)]
        if not cols:
            raise ValueError(f"{domain}（{prefix}*）の列がありません")
        values = body[[ID_COL, *cols]].melt(id_vars=ID_COL, var_name="item_id", value_name="value")

        flag_prefix = FLAG_PREFIXES.get(prefix)
        if flag_prefix:
            flag_cols = {
                c[len(flag_prefix) :]: c for c in body.columns if c.startswith(flag_prefix)
            }
            flags = body[[ID_COL, *flag_cols.values()]].melt(
                id_vars=ID_COL, var_name="flag_id", value_name="not_relevant"
            )
            flags["item_id"] = prefix + flags["flag_id"].str[len(flag_prefix) :]
            # フラグ列名が「<項目名>_無関係フラグ」になっていることを確認する
            for suffix, fc in flag_cols.items():
                if labels[fc] != labels[prefix + suffix] + FLAG_SUFFIX:
                    raise ValueError(f"無関係フラグの対応が取れません: {fc}")
            values = values.merge(
                flags[[ID_COL, "item_id", "not_relevant"]], on=[ID_COL, "item_id"], how="left"
            )
            values["not_relevant"] = values["not_relevant"] == "1"
        else:
            values["not_relevant"] = False

        values["domain"] = domain
        values["item"] = values["item_id"].map(labels)
        values["item_order"] = values["item_id"].map({c: i for i, c in enumerate(cols)})

        counts = values.dropna(subset=["value"]).groupby(ID_COL).size()
        partial = counts[counts != len(cols)]
        if not partial.empty:
            ids = partial.index.tolist()
            raise ValueError(f"{domain}の項目が一部だけ欠けている職業があります: 収録番号 {ids}")
        frames.append(values)

    scores = pd.concat(frames, ignore_index=True).dropna(subset=["value"])
    scores = scores.rename(columns={ID_COL: "occupation_id"})
    scores["occupation_id"] = scores["occupation_id"].astype(int)
    scores["value"] = scores["value"].astype(float)
    scores["domain_order"] = scores["domain"].map({d: i for i, d in enumerate(DOMAINS.values())})
    scores = scores.sort_values(["occupation_id", "domain_order", "item_order"])
    return scores[
        ["occupation_id", "domain", "item_id", "item", "item_order", "value", "not_relevant"]
    ].reset_index(drop=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "path", nargs="?", type=Path, help="元データのパス（省略時は data/raw/ から探す）"
    )
    parser.add_argument(
        "--downloaded",
        required=True,
        type=dt.date.fromisoformat,
        help="job tag からダウンロードした日（YYYY-MM-DD）",
    )
    args = parser.parse_args(argv)
    path = args.path or find_raw_file()
    body, labels, preamble = read_raw(path)

    occupations = build_occupations(body)
    scores = build_scores(body, labels)
    source = extract_source(path, preamble) | {"downloaded": args.downloaded.isoformat()}

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    occupations.to_csv(PROCESSED_DIR / "occupations.csv", index=False)
    scores.to_csv(PROCESSED_DIR / "scores.csv", index=False)
    (PROCESSED_DIR / "source.json").write_text(
        json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"入力: {path.name}（{source['version']}、最終更新日 {source['last_updated']}）")
    print(f"職業: {len(occupations)} 件")
    summary = scores.groupby("domain", sort=False).agg(
        職業数=("occupation_id", "nunique"), 項目数=("item_id", "nunique")
    )
    print(summary.to_string())


if __name__ == "__main__":
    main()
