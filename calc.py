"""職業比較の計算ロジック。画面（app.py）から独立させ、テストできるようにする。

入力はすべて data/processed/scores.csv の形式（縦持ち）の DataFrame。
列: occupation_id, domain, item_id, item, item_order, value, not_relevant
前提: 職業ごとに、各領域の項目は全部そろっているか全部ないか（scripts/prepare_data.py で確認）。
     一部だけ欠けると、中心化に使う項目と類似度で使う共通の項目がずれ、水準の影響が残る。

用語:
  正規化値（norm） 領域ごとに、全職業の最小値を 0、最大値を 1 にした値。
                   領域によって尺度が違う（スキルは最大 7 近く、興味は 1〜5 など）ため、
                   比較と類似度はこの値で行う。
  中心化値（centered） 正規化値から、(1) その項目の全職業の平均を引き、
                   (2) さらにその職業のその領域内の平均を引いた値。
                   (1) でどの職業でも高い項目の影響を除き、(2) で職業全体の水準
                   （どの項目も高い・低い）を除く。残るのは「その職業ならではの凸凹の形」。
                   (2) がないと、どの項目も低い職業同士（例: パン職人とデータ入力）が
                   仕事の中身と関係なく似ていると判定される。
  類似度           中心化値のコサイン類似度（−1〜1）。1 なら特徴の形が同じ、
                   0 なら関係がない、−1 なら特徴が逆。
                   各項目に 1/√(その領域の項目数) の重みを掛けてから全領域まとめて計算するので、
                   項目数の多い領域（スキル 39 項目）が少ない領域（興味 6 項目）を圧倒しない。
                   （領域ごとにコサインを求めて平均する方式は、項目の少ない領域の
                   偶然の一致に引きずられやすいため採らない）
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd

DOMAINS = ["スキル", "知識", "興味", "仕事価値観"]


def normalize(scores: pd.DataFrame) -> pd.DataFrame:
    """領域ごとに min-max で 0〜1 に変換した列 norm と、
    norm から項目の平均と職業の領域内の平均を引いた列 centered を加えて返す。"""
    grouped = scores.groupby("domain")["value"]
    low, high = grouped.transform("min"), grouped.transform("max")
    span = (high - low).replace(0, np.nan)
    norm = ((scores["value"] - low) / span).fillna(0.0)
    by_item = norm - norm.groupby(scores["item_id"]).transform("mean")
    level = by_item.groupby([scores["occupation_id"], scores["domain"]]).transform("mean")
    return scores.assign(norm=norm, centered=by_item - level)


def _select(scores: pd.DataFrame, domains: Sequence[str] | None) -> pd.DataFrame:
    if domains is None:
        return scores
    unknown = set(domains) - set(scores["domain"])
    if unknown:
        raise ValueError(f"不明な領域: {sorted(unknown)}")
    return scores[scores["domain"].isin(domains)]


def _domain_sums(scores: pd.DataFrame, base: int, domains: Sequence[str] | None) -> pd.DataFrame:
    """基準の職業と各職業について、コサイン類似度の材料（重み付きの積和）を領域ごとに返す。

    行は (occupation_id, domain)、列は xy（内積）, xx（相手のノルム²）, yy（基準のノルム²）。
    重みは 1/(基準の職業のその領域の項目数)（中心化値に 1/√n を掛けたことに相当）。
    両方に値がある項目だけを使う。基準の職業にデータがなければ空。
    """
    selected = _select(scores, domains)
    base_rows = selected[selected["occupation_id"] == base]
    if base_rows.empty:
        return pd.DataFrame(columns=["xy", "xx", "yy"])

    base_c = base_rows.set_index("item_id")["centered"]
    weight = 1 / base_rows.groupby("domain")["item_id"].nunique()
    others = selected[selected["item_id"].isin(base_c.index)]
    x = others["centered"]
    y = others["item_id"].map(base_c)
    w = others["domain"].map(weight)
    return (
        others.assign(xy=w * x * y, xx=w * x * x, yy=w * y * y)
        .groupby(["occupation_id", "domain"])[["xy", "xx", "yy"]]
        .sum()
    )


def _cosine(sums: pd.DataFrame) -> pd.Series:
    """職業ごとに積和を足し合わせてコサイン類似度にする。ノルムが 0 なら 0（特徴なし）。"""
    total = sums.groupby("occupation_id").sum()
    denom = np.sqrt(total["xx"] * total["yy"])
    return (total["xy"] / denom.where(denom > 0)).fillna(0.0).clip(-1.0, 1.0)


def compare(
    scores: pd.DataFrame, a: int, b: int, domains: Sequence[str] | None = None
) -> pd.DataFrame:
    """2つの職業の項目ごとの値を並べる。

    どちらか一方にしか値がない項目も含める（もう一方は NaN）。
    列: domain, item, value_a, value_b, norm_a, norm_b, diff（norm_b − norm_a）,
        not_relevant_a, not_relevant_b
    """
    selected = _select(scores, domains)
    cols = ["item_id", "value", "norm", "not_relevant"]
    pa = selected.loc[selected["occupation_id"] == a, cols]
    pb = selected.loc[selected["occupation_id"] == b, cols]
    items = (
        selected[["domain", "item_id", "item", "item_order"]]
        .drop_duplicates("item_id")
        .loc[lambda d: d["item_id"].isin(set(pa["item_id"]) | set(pb["item_id"]))]
    )
    merged = items.merge(pa, on="item_id", how="left").merge(
        pb, on="item_id", how="left", suffixes=("_a", "_b")
    )
    merged["diff"] = merged["norm_b"] - merged["norm_a"]
    merged["domain_order"] = merged["domain"].map({d: i for i, d in enumerate(DOMAINS)})
    merged = merged.sort_values(["domain_order", "item_order"]).reset_index(drop=True)
    return merged[
        [
            "domain",
            "item",
            "value_a",
            "value_b",
            "norm_a",
            "norm_b",
            "diff",
            "not_relevant_a",
            "not_relevant_b",
        ]
    ]


def similarity(
    scores: pd.DataFrame, a: int, b: int, domains: Sequence[str] | None = None
) -> float | None:
    """2つの職業の類似度（−1〜1）。両方にデータがある領域だけで計算する。

    共通する領域がなければ None。
    """
    sums = _domain_sums(scores, a, domains)
    if sums.empty or b not in sums.index.get_level_values("occupation_id"):
        return None
    return float(_cosine(sums.loc[[b]]).iloc[0])


def rank_similar(
    scores: pd.DataFrame,
    base: int,
    domains: Sequence[str] | None = None,
    top_n: int | None = 10,
) -> pd.DataFrame:
    """基準の職業に似ている職業を、類似度の高い順に返す（基準の職業自身は除く）。

    基準の職業にデータがある領域をすべて持つ職業だけを対象にする
    （比べる領域の数が職業ごとに違うと、類似度を公平に比べられないため）。
    列: rank, occupation_id, similarity
    """
    sums = _domain_sums(scores, base, domains)
    if sums.empty:
        return pd.DataFrame(columns=["rank", "occupation_id", "similarity"])

    n_domains = sums.groupby("occupation_id").size()
    complete = n_domains.index[n_domains == n_domains.get(base, 0)].drop(base, errors="ignore")
    sim = _cosine(sums.loc[complete]).rename("similarity")
    ranked = (
        sim.reset_index()
        .sort_values(["similarity", "occupation_id"], ascending=[False, True])
        .reset_index(drop=True)
    )
    if top_n is not None:
        ranked = ranked.head(top_n)
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked
