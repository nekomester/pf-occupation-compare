"""職業比較の計算ロジック。画面（app.py）から独立させ、テストできるようにする。

入力はすべて data/processed/scores.csv の形式（縦持ち）の DataFrame。
列: occupation_id, domain, item_id, item, item_order, value, not_relevant

用語:
  正規化値（norm） 領域ごとに、全職業の最小値を 0、最大値を 1 にした値。
                   領域によって尺度が違う（スキルは最大 7 近く、興味は 1〜5 など）ため、
                   比較と類似度はこの値で行う。
  類似度           1 − RMSE（正規化値の差の二乗平均平方根）。1 なら全項目が同じ値。
                   二乗誤差を領域ごとに平均してから領域間で平均するので、
                   項目数の多い領域（スキル 39 項目）が少ない領域（興味 6 項目）を圧倒しない。
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd

DOMAINS = ["スキル", "知識", "興味", "仕事価値観"]


def normalize(scores: pd.DataFrame) -> pd.DataFrame:
    """領域ごとに min-max で 0〜1 に変換した列 norm を加えて返す。"""
    grouped = scores.groupby("domain")["value"]
    low, high = grouped.transform("min"), grouped.transform("max")
    span = (high - low).replace(0, np.nan)
    return scores.assign(norm=((scores["value"] - low) / span).fillna(0.0))


def _select(scores: pd.DataFrame, domains: Sequence[str] | None) -> pd.DataFrame:
    if domains is None:
        return scores
    unknown = set(domains) - set(scores["domain"])
    if unknown:
        raise ValueError(f"不明な領域: {sorted(unknown)}")
    return scores[scores["domain"].isin(domains)]


def _domain_mse(scores: pd.DataFrame, base: int, domains: Sequence[str] | None) -> pd.DataFrame:
    """基準の職業と各職業の、領域ごとの平均二乗誤差（職業 × 領域）を返す。

    基準の職業にデータがない領域は列に含めない。相手にデータがない領域は NaN。
    """
    selected = _select(scores, domains)
    base_rows = selected[selected["occupation_id"] == base]
    if base_rows.empty:
        return pd.DataFrame()

    base_norm = base_rows.set_index("item_id")["norm"]
    others = selected[selected["item_id"].isin(base_norm.index)]
    sq = (others["norm"] - others["item_id"].map(base_norm)) ** 2
    mse = others.assign(sq=sq).groupby(["occupation_id", "domain"])["sq"].mean().unstack("domain")
    return mse.reindex(columns=[d for d in DOMAINS if d in set(base_rows["domain"])])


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
    """2つの職業の類似度（0〜1）。両方にデータがある領域だけで計算する。

    共通する領域がなければ None。
    """
    mse = _domain_mse(scores, a, domains)
    if b not in mse.index:
        return None
    row = mse.loc[b].dropna()
    if row.empty:
        return None
    return float(1 - np.sqrt(row.mean()))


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
    mse = _domain_mse(scores, base, domains)
    if mse.empty or mse.columns.empty:
        return pd.DataFrame(columns=["rank", "occupation_id", "similarity"])

    mse = mse.drop(index=base, errors="ignore").dropna()
    sim = (1 - np.sqrt(mse.mean(axis=1))).rename("similarity")
    ranked = (
        sim.reset_index()
        .sort_values(["similarity", "occupation_id"], ascending=[False, True])
        .reset_index(drop=True)
    )
    if top_n is not None:
        ranked = ranked.head(top_n)
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked
