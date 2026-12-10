import math

import pandas as pd
import pytest

from calc import compare, normalize, rank_similar, similarity


def make_scores(rows: list[tuple[int, str, str, float]]) -> pd.DataFrame:
    """(occupation_id, domain, item, value) の行から scores.csv 形式の DataFrame を作る。"""
    df = pd.DataFrame(rows, columns=["occupation_id", "domain", "item", "value"])
    df["item_id"] = df["domain"] + ":" + df["item"]
    df["item_order"] = df.groupby("domain")["item"].transform(
        lambda s: s.map({v: i for i, v in enumerate(dict.fromkeys(s))})
    )
    df["not_relevant"] = False
    return df


@pytest.fixture
def scores() -> pd.DataFrame:
    # スキルは 0〜4、興味は 1〜5 の尺度。正規化するとどちらも 0〜1 になる。
    return normalize(
        make_scores(
            [
                (1, "スキル", "s1", 0.0),
                (1, "スキル", "s2", 4.0),
                (1, "興味", "i1", 1.0),
                (2, "スキル", "s1", 0.0),
                (2, "スキル", "s2", 4.0),
                (2, "興味", "i1", 5.0),
                (3, "スキル", "s1", 2.0),
                (3, "スキル", "s2", 2.0),
                (3, "興味", "i1", 1.0),
                (4, "スキル", "s1", 0.0),  # 興味のデータがない職業
                (4, "スキル", "s2", 4.0),
            ]
        )
    )


def test_normalize_per_domain(scores: pd.DataFrame) -> None:
    skill = scores[scores["domain"] == "スキル"]
    interest = scores[scores["domain"] == "興味"]

    assert skill["norm"].min() == 0.0 and skill["norm"].max() == 1.0
    assert interest["norm"].min() == 0.0 and interest["norm"].max() == 1.0
    assert (
        scores.loc[(scores["occupation_id"] == 3) & (scores["item"] == "s1"), "norm"].item() == 0.5
    )


def test_normalize_constant_domain_is_zero() -> None:
    df = normalize(make_scores([(1, "興味", "i1", 3.0), (2, "興味", "i1", 3.0)]))

    assert df["norm"].tolist() == [0.0, 0.0]


def test_similarity_identical_is_one(scores: pd.DataFrame) -> None:
    assert similarity(scores, 1, 1) == 1.0


def test_similarity_weights_domains_equally(scores: pd.DataFrame) -> None:
    # 職業1と2: スキルは同じ（MSE 0）、興味は正規化値で 0 と 1（MSE 1）
    # → 領域の平均 MSE = 0.5、類似度 = 1 − √0.5
    assert similarity(scores, 1, 2) == pytest.approx(1 - math.sqrt(0.5))
    # 職業1と3: スキルは 0.5 ずつ違う（MSE 0.25）、興味は同じ（MSE 0）
    assert similarity(scores, 1, 3) == pytest.approx(1 - math.sqrt(0.125))


def test_similarity_uses_common_domains_only(scores: pd.DataFrame) -> None:
    # 職業4は興味のデータがないので、スキルだけで比べる（同じ値）
    assert similarity(scores, 1, 4) == 1.0


def test_similarity_with_selected_domains(scores: pd.DataFrame) -> None:
    assert similarity(scores, 1, 2, domains=["スキル"]) == 1.0
    assert similarity(scores, 1, 2, domains=["興味"]) == 0.0


def test_similarity_without_common_domain_is_none(scores: pd.DataFrame) -> None:
    assert similarity(scores, 4, 1, domains=["興味"]) is None


def test_unknown_domain_raises(scores: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="不明な領域"):
        similarity(scores, 1, 2, domains=["存在しない"])


def test_rank_similar_orders_by_similarity(scores: pd.DataFrame) -> None:
    ranked = rank_similar(scores, 1)

    # 職業4は基準の職業が持つ「興味」がないので候補から外れる
    assert ranked["occupation_id"].tolist() == [3, 2]
    assert ranked["rank"].tolist() == [1, 2]
    assert ranked["similarity"].iloc[0] == pytest.approx(1 - math.sqrt(0.125))


def test_rank_similar_top_n_and_domains(scores: pd.DataFrame) -> None:
    ranked = rank_similar(scores, 1, domains=["スキル"], top_n=2)

    # スキルだけなら職業2と4が同点（類似度1）。同点は収録番号順。
    assert ranked["occupation_id"].tolist() == [2, 4]


def test_rank_similar_base_without_data_is_empty(scores: pd.DataFrame) -> None:
    assert rank_similar(scores, 4, domains=["興味"]).empty
    assert rank_similar(scores, 999).empty


def test_compare_includes_items_missing_on_one_side(scores: pd.DataFrame) -> None:
    result = compare(scores, 1, 4)

    assert result["item"].tolist() == ["s1", "s2", "i1"]
    interest = result[result["item"] == "i1"].iloc[0]
    assert interest["value_a"] == 1.0
    assert pd.isna(interest["value_b"]) and pd.isna(interest["diff"])


def test_compare_diff_is_b_minus_a(scores: pd.DataFrame) -> None:
    result = compare(scores, 1, 3, domains=["スキル"])

    assert result["diff"].tolist() == [0.5, -0.5]
