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
    # 中心化値（項目の平均と、職業の領域内の平均を引いた値。
    # この fixture では職業の領域内の平均がもともと 0 なので、項目の平均を引くだけと同じ）:
    #   スキル: 職業1・2・4 は同じ向きの特徴、職業3 はその逆
    #   興味:   職業1 と 2 は逆の特徴、職業3 はどの項目も平均ちょうど（特徴なし）
    return normalize(
        make_scores(
            [
                (1, "スキル", "s1", 4.0),
                (1, "スキル", "s2", 0.0),
                (1, "興味", "i1", 5.0),
                (1, "興味", "i2", 1.0),
                (2, "スキル", "s1", 4.0),
                (2, "スキル", "s2", 0.0),
                (2, "興味", "i1", 1.0),
                (2, "興味", "i2", 5.0),
                (3, "スキル", "s1", 0.0),
                (3, "スキル", "s2", 4.0),
                (3, "興味", "i1", 3.0),
                (3, "興味", "i2", 3.0),
                (4, "スキル", "s1", 4.0),  # 興味のデータがない職業
                (4, "スキル", "s2", 0.0),
            ]
        )
    )


def test_normalize_per_domain(scores: pd.DataFrame) -> None:
    skill = scores[scores["domain"] == "スキル"]
    interest = scores[scores["domain"] == "興味"]

    assert skill["norm"].min() == 0.0 and skill["norm"].max() == 1.0
    assert interest["norm"].min() == 0.0 and interest["norm"].max() == 1.0
    assert (
        scores.loc[(scores["occupation_id"] == 3) & (scores["item"] == "i1"), "norm"].item() == 0.5
    )


def test_normalize_centers_items_and_occupation_level(scores: pd.DataFrame) -> None:
    level = scores.groupby(["occupation_id", "domain"])["centered"].mean()

    assert level.abs().max() == pytest.approx(0.0)
    # s1 の正規化値は 1, 1, 0, 1（平均 0.75）。職業3のスキルは (−0.75, 0.75) で平均 0
    assert scores.loc[
        (scores["occupation_id"] == 3) & (scores["item"] == "s1"), "centered"
    ].item() == pytest.approx(-0.75)


def test_similarity_ignores_overall_level() -> None:
    # 職業2は職業1の全項目を 1 ずつ上げた形（水準だけ違う）。職業3は形が逆。
    df = normalize(
        make_scores(
            [
                (1, "スキル", "s1", 3.0),
                (1, "スキル", "s2", 2.0),
                (1, "スキル", "s3", 1.0),
                (2, "スキル", "s1", 4.0),
                (2, "スキル", "s2", 3.0),
                (2, "スキル", "s3", 2.0),
                (3, "スキル", "s1", 1.0),
                (3, "スキル", "s2", 2.0),
                (3, "スキル", "s3", 3.0),
            ]
        )
    )

    assert similarity(df, 1, 2) == pytest.approx(1.0)
    assert rank_similar(df, 1)["occupation_id"].tolist() == [2, 3]


def test_normalize_constant_domain_is_zero() -> None:
    df = normalize(make_scores([(1, "興味", "i1", 3.0), (2, "興味", "i1", 3.0)]))

    assert df["norm"].tolist() == [0.0, 0.0]
    assert df["centered"].tolist() == [0.0, 0.0]


def test_similarity_identical_is_one(scores: pd.DataFrame) -> None:
    assert similarity(scores, 1, 1) == pytest.approx(1.0)


def test_similarity_combines_domains(scores: pd.DataFrame) -> None:
    # 中心化値（正規化値 − 項目平均）
    #   職業1: スキル (0.25, −0.25)、興味 (0.5, −0.5)
    #   職業2: スキル (0.25, −0.25)、興味 (−0.5, 0.5)
    #   職業3: スキル (−0.75, 0.75)、興味 (0, 0)
    # 各領域 2 項目なので重みは 1/2。
    # 1と2: 内積 = (0.125 − 0.5)/2 = −0.1875、ノルム² はどちらも (0.125 + 0.5)/2 = 0.3125
    assert similarity(scores, 1, 2) == pytest.approx(-0.6)
    # 1と3: 内積 = −0.375/2、職業3のノルム² = 1.125/2 → −0.1875/√(0.5625 × 0.3125) = −1/√5
    assert similarity(scores, 1, 3) == pytest.approx(-1 / math.sqrt(5))


def test_similarity_not_dominated_by_item_count(scores: pd.DataFrame) -> None:
    # スキルの項目を倍に増やしても（同じ値の項目を足しても）類似度は変わらない
    extra = scores[scores["domain"] == "スキル"].assign(
        item=lambda d: d["item"] + "_copy", item_id=lambda d: d["item_id"] + "_copy"
    )
    doubled = pd.concat([scores, extra], ignore_index=True)

    assert similarity(doubled, 1, 2) == pytest.approx(similarity(scores, 1, 2))
    assert similarity(doubled, 1, 3) == pytest.approx(similarity(scores, 1, 3))


def test_similarity_ignores_level_per_domain(scores: pd.DataFrame) -> None:
    # 職業1をもとに、スキルは全項目 +1、興味は全項目 −1 ずらした職業5を足す
    shifted = scores[scores["occupation_id"] == 1].assign(
        occupation_id=5,
        value=lambda d: d["value"] + d["domain"].map({"スキル": 1.0, "興味": -1.0}),
    )
    df = normalize(
        pd.concat([scores, shifted], ignore_index=True).drop(columns=["norm", "centered"])
    )

    assert similarity(df, 1, 5) == pytest.approx(1.0)


def test_similarity_without_features_is_zero(scores: pd.DataFrame) -> None:
    # 職業3の興味は中心化値がすべて 0（特徴なし）なので、ノルムが 0 になり類似度は 0
    assert similarity(scores, 1, 3, domains=["興味"]) == 0.0


def test_similarity_uses_common_domains_only(scores: pd.DataFrame) -> None:
    # 職業4は興味のデータがないので、スキルだけで比べる（同じ向き）
    assert similarity(scores, 1, 4) == pytest.approx(1.0)


def test_similarity_with_selected_domains(scores: pd.DataFrame) -> None:
    assert similarity(scores, 1, 2, domains=["スキル"]) == pytest.approx(1.0)
    assert similarity(scores, 1, 2, domains=["興味"]) == pytest.approx(-1.0)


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
    assert ranked["similarity"].tolist() == pytest.approx([-1 / math.sqrt(5), -0.6])


def test_rank_similar_top_n_and_domains(scores: pd.DataFrame) -> None:
    ranked = rank_similar(scores, 1, domains=["スキル"], top_n=2)

    # スキルだけなら職業2と4が同点（類似度1）。同点は収録番号順。
    assert ranked["occupation_id"].tolist() == [2, 4]


def test_rank_similar_base_without_data_is_empty(scores: pd.DataFrame) -> None:
    assert rank_similar(scores, 4, domains=["興味"]).empty
    assert rank_similar(scores, 999).empty


def test_compare_includes_items_missing_on_one_side(scores: pd.DataFrame) -> None:
    result = compare(scores, 1, 4)

    assert result["item"].tolist() == ["s1", "s2", "i1", "i2"]
    interest = result[result["item"] == "i1"].iloc[0]
    assert interest["value_a"] == 5.0
    assert pd.isna(interest["value_b"]) and pd.isna(interest["diff"])


def test_compare_diff_is_b_minus_a(scores: pd.DataFrame) -> None:
    result = compare(scores, 1, 3, domains=["スキル"])

    assert result["diff"].tolist() == [-1.0, 1.0]
