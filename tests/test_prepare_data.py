from pathlib import Path

import pytest

from scripts.prepare_data import build_occupations, build_scores, extract_source, read_raw

# 簡易版の形式を縮めた擬似データ（説明行 → 列名の行 → IPD_ID の行 → データ → 末尾の空行）
RAW_LINES = [
    "1,,日本版O-NET「インプットデータ」,,,,,,,,,",
    "2,,【簡易版数値系ダウンロードデータ】,,,※注記,,,,,,",
    "3,,version 7.00,,,,,,,,,",
    "4,,【最終更新日】,,,職業ごとの注記,,,,,,",
    "5,,2026/2/10,,,,,,,,,",
    "6,,収録番号,職業名,現実的,達成感,読解力,傾聴力,読解力_無関係フラグ,傾聴力_無関係フラグ,事務処理,事務処理_無関係フラグ",
    "7,,IPD_01_01_001,IPD_02_01_001,IPD_04_01_001,IPD_04_02_001,IPD_04_03_01_001,IPD_04_03_01_002,IPD_04_03_02_001,IPD_04_03_02_002,IPD_04_04_01_001,IPD_04_04_02_001",
    "8,1,1,職業A,2.5,3.0,2.0,4.0,0,1,1.5,0",
    "9,2,3,職業B,3.5,,1.0,2.0,1,0,,",
    ",,,,,,,,,,,",
]


@pytest.fixture
def raw_file(tmp_path: Path) -> Path:
    path = tmp_path / "IPD_DL_numeric_7_00.csv"
    path.write_bytes("\n".join(RAW_LINES).encode("cp932"))
    return path


def test_read_raw_skips_preamble_and_blank_rows(raw_file: Path) -> None:
    body, labels, preamble = read_raw(raw_file)

    assert len(body) == 2
    assert labels["IPD_04_03_01_001"] == "読解力"
    assert len(preamble) == 5


def test_extract_source(raw_file: Path) -> None:
    _, _, preamble = read_raw(raw_file)

    assert extract_source(raw_file, preamble) == {
        "file": "IPD_DL_numeric_7_00.csv",
        "title": "簡易版数値系ダウンロードデータ",
        "version": "7.00",
        "last_updated": "2026/2/10",
    }


def test_build_occupations(raw_file: Path) -> None:
    body, _, _ = read_raw(raw_file)

    occ = build_occupations(body)

    assert occ.to_dict("records") == [
        {"occupation_id": 1, "name": "職業A"},
        {"occupation_id": 3, "name": "職業B"},
    ]


def test_build_scores(raw_file: Path) -> None:
    body, labels, _ = read_raw(raw_file)

    scores = build_scores(body, labels)

    a = scores[scores["occupation_id"] == 1]
    assert a[["domain", "item", "value", "not_relevant"]].values.tolist() == [
        ["スキル", "読解力", 2.0, False],
        ["スキル", "傾聴力", 4.0, True],
        ["知識", "事務処理", 1.5, False],
        ["興味", "現実的", 2.5, False],
        ["仕事価値観", "達成感", 3.0, False],
    ]
    # 値のない項目（職業Bの仕事価値観・知識）は出力しない
    b = scores[scores["occupation_id"] == 3]
    assert set(b["domain"]) == {"スキル", "興味"}
    assert b.loc[b["item"] == "読解力", "not_relevant"].item()


def test_build_scores_rejects_partially_missing_domain(raw_file: Path) -> None:
    body, labels, _ = read_raw(raw_file)
    body.loc[body["IPD_01_01_001"] == "3", "IPD_04_03_01_002"] = None  # 職業Bの傾聴力だけ欠ける

    with pytest.raises(ValueError, match="一部だけ欠けている"):
        build_scores(body, labels)
