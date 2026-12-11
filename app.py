"""職業比較アプリの画面。計算は calc.py、データは data/processed/ を使う。

起動: uv run streamlit run app.py
"""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from calc import DOMAINS, compare, normalize, rank_similar, similarity

DATA_DIR = Path(__file__).parent / "data" / "processed"

# 職業A・Bの色（どちらの職業かを表す。凡例と表を必ず併記する）
COLOR_A = "#257de0"
COLOR_B = "#f47230"
GRID_COLOR = "#e5e5e5"

RADAR_MAX_ITEMS = 12  # 項目数がこれ以下の領域はレーダーチャート、超える領域は差の大きい項目の図
TOP_DIFF_ITEMS = 10
SIMILAR_TOP_N = 10
DEFAULT_PAIR = ("看護師", "薬剤師")

PLOTLY_CONFIG = {"displayModeBar": False}

# 領域ごとの回答尺度（JILPT 資料シリーズ No.260 p.25・p.51、No.310 p.62〜66）
SCALES = {
    "スキル": dict(
        label="レベル", low=0, high=7, note="0〜7 の8段階。目安の文言が項目ごとに異なる"
    ),
    "知識": dict(label="重要度", low=0, high=5, note="0（仕事とは無関係）〜5 の6段階"),
    "興味": dict(label="向いている程度", low=1, high=5, note="1〜5 の5段階"),
    "仕事価値観": dict(label="満足感の得やすさ", low=1, high=5, note="1〜5 の5段階"),
}


@st.cache_data
def load_data() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:
    occupations = pd.read_csv(DATA_DIR / "occupations.csv")
    scores = normalize(pd.read_csv(DATA_DIR / "scores.csv"))
    source = json.loads((DATA_DIR / "source.json").read_text(encoding="utf-8"))
    return occupations, scores, source


@st.cache_data
def ranking(base: int, domains: tuple[str, ...]) -> pd.DataFrame:
    _, scores, _ = load_data()
    return rank_similar(scores, base, list(domains), top_n=None)


def default_index(names: pd.Series, name: str, fallback: int) -> int:
    hits = names.index[names == name]
    return int(names.index.get_loc(hits[0])) if len(hits) else fallback


def base_layout(height: int) -> dict:
    return dict(
        height=height,
        margin=dict(l=10, r=10, t=40, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=13),
    )


def wrap_label(text: str, width: int = 5) -> str:
    """スマホで項目名が切れないよう、width 文字ごとに改行する。"""
    return "<br>".join(text[i : i + width] for i in range(0, len(text), width))


def radar_chart(df: pd.DataFrame, name_a: str, name_b: str, scale: dict):
    labels = [wrap_label(t) for t in df["item"]]
    theta = [*labels, labels[0]]  # 線を閉じるため先頭を末尾に足す
    fig = go.Figure()
    for col, name, color in [("value_a", name_a, COLOR_A), ("value_b", name_b, COLOR_B)]:
        r = [*df[col], df[col].iloc[0]]
        fig.add_trace(
            go.Scatterpolar(
                r=r,
                theta=theta,
                name=name,
                mode="lines+markers",
                line=dict(color=color, width=2),
                marker=dict(size=8, color=color, line=dict(color="white", width=2)),
                fill="toself",
                fillcolor=color + "1f",  # 塗りは薄く（約12%）
                customdata=[*df["item"], df["item"].iloc[0]],
                hovertemplate="%{customdata}: %{r:.2f}<extra>" + name + "</extra>",
            )
        )
    fig.update_layout(
        **base_layout(420),
        polar=dict(
            # 項目名が左右の端で切れないよう、円を横方向に縮めて両脇にラベルの余白を取る
            domain=dict(x=[0.2, 0.8]),
            bgcolor="rgba(0,0,0,0)",
            angularaxis=dict(gridcolor=GRID_COLOR, rotation=90, direction="clockwise"),
            radialaxis=dict(
                range=[scale["low"], scale["high"]],
                dtick=1,
                gridcolor=GRID_COLOR,
                tickfont=dict(size=10),
            ),
        ),
    )
    return fig


def diff_chart(df: pd.DataFrame, name_a: str, name_b: str, scale: dict):
    """差の大きい項目について、A と B の値を線で結んだ点で並べる（ダンベルチャート）。"""
    top = (
        df.dropna(subset=["diff"])
        .assign(abs_diff=lambda d: d["diff"].abs())
        .nlargest(TOP_DIFF_ITEMS, "abs_diff")
        .iloc[::-1]  # 差の大きい項目を上にする
    )
    # スマホ幅で図の領域を広く取るため、長い項目名は改行する
    labels = [wrap_label(t, width=7) for t in top["item"]]
    fig = go.Figure()
    seg_x, seg_y = [], []
    for label, (_, row) in zip(labels, top.iterrows(), strict=True):
        seg_x += [row["value_a"], row["value_b"], None]
        seg_y += [label, label, None]
    fig.add_trace(
        go.Scatter(
            x=seg_x,
            y=seg_y,
            mode="lines",
            line=dict(color="#b5b5b5", width=2),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    for col, name, color in [("value_a", name_a, COLOR_A), ("value_b", name_b, COLOR_B)]:
        fig.add_trace(
            go.Scatter(
                x=top[col],
                y=labels,
                customdata=top["item"],
                name=name,
                mode="markers",
                marker=dict(size=12, color=color, line=dict(color="white", width=2)),
                hovertemplate="%{customdata}: %{x:.2f}<extra>" + name + "</extra>",
            )
        )
    fig.update_layout(
        **base_layout(100 + 44 * len(top)),
        # 差を実際より大きく見せないよう、軸は尺度の全範囲に固定する
        xaxis=dict(
            title=f"{scale['label']}（{scale['low']}〜{scale['high']}）",
            range=[scale["low"] - 0.2, scale["high"] + 0.2],
            dtick=1,
            gridcolor=GRID_COLOR,
            zeroline=False,
        ),
        yaxis=dict(automargin=True),
        hovermode="closest",
    )
    return fig


def detail_table(df: pd.DataFrame, name_a: str, name_b: str) -> pd.DataFrame:
    note = pd.Series("", index=df.index)
    # 片方にしか値がない項目は NaN になるので、fillna してから真偽で使う
    note[df["not_relevant_a"].fillna(False).astype(bool)] += "A: 無関係 "
    note[df["not_relevant_b"].fillna(False).astype(bool)] += "B: 無関係"
    return pd.DataFrame(
        {
            "項目": df["item"],
            f"A: {name_a}": df["value_a"],
            f"B: {name_b}": df["value_b"],
            "差（B−A）": df["value_b"] - df["value_a"],
            "備考": note.str.strip(),
        }
    )


def similar_table(base: int, domains: tuple[str, ...], names: pd.Series) -> None:
    ranked = ranking(base, domains).head(SIMILAR_TOP_N)
    if ranked.empty:
        st.info("この職業は選んだ領域のデータがないため、似ている職業を計算できません。")
        return
    st.dataframe(
        ranked.assign(職業名=ranked["occupation_id"].map(names))[["rank", "職業名", "similarity"]],
        hide_index=True,
        width="stretch",
        column_config={
            # スマホ幅で類似度の列が切れないよう、順位と類似度の列は固定幅にする
            "rank": st.column_config.NumberColumn("順位", width=44),
            "職業名": st.column_config.TextColumn("職業名"),
            "similarity": st.column_config.NumberColumn("類似度", format="%.3f", width=64),
        },
    )


# ---------------------------------------------------------------- 画面

st.set_page_config(page_title="職業比較 | job tag データ", page_icon="📊", layout="centered")

occupations, scores, source = load_data()
names = occupations.set_index("occupation_id")["name"]

st.title("職業比較")
st.caption(
    "2つの職業のスキル・知識・興味・仕事価値観を、"
    "job tag（職業情報提供サイト）の数値データで比べます。"
)

# 職種を表す語が後ろに来る名前が多い（小学校教員、外科医）ので、前方一致ではなく部分一致で絞り込む
st.caption("職業名の一部を入力すると候補を絞り込めます。  \n例: 教員、事務、エンジニア")
col_a, col_b = st.columns(2)
a = col_a.selectbox(
    "職業A",
    names.index,
    index=default_index(names, DEFAULT_PAIR[0], 0),
    format_func=names.get,
    filter_mode="contains",
)
b = col_b.selectbox(
    "職業B",
    names.index,
    index=default_index(names, DEFAULT_PAIR[1], 1),
    format_func=names.get,
    filter_mode="contains",
)
selected = st.pills("比べる領域", DOMAINS, selection_mode="multi", default=DOMAINS)
domains = tuple(d for d in DOMAINS if d in (selected or []))

if not domains:
    st.warning("比べる領域を1つ以上選んでください。")
    st.stop()
if a == b:
    st.info("異なる2つの職業を選んでください。")
    st.stop()

name_a, name_b = names[a], names[b]

# --- 概要: 類似度と順位
sim = similarity(scores, a, b, list(domains))
ranked_a = ranking(a, domains)
rank_hit = ranked_a.loc[ranked_a["occupation_id"] == b, "rank"]

m1, m2 = st.columns(2)
m1.metric(
    "類似度",
    "—" if sim is None else f"{sim:.3f}",
    help="−1〜1。1 に近いほど職業の特徴が似ている。0 は関係なし。計算方法はページ下部を参照。",
)
m2.metric(
    f"{name_a}に似ている順",
    f"{int(rank_hit.iloc[0])}位 / {len(ranked_a)}職業" if len(rank_hit) else "—",
    help="職業Aと比べられる職業の中での、職業Bの順位。",
)

available = scores.groupby("occupation_id")["domain"].unique()
notes = []
for occ, name in [(a, name_a), (b, name_b)]:
    lacking = [d for d in domains if d not in set(available.get(occ, []))]
    if lacking:
        notes.append(f"{name}は" + "".join(f"「{d}」" for d in lacking) + "のデータがありません。")
if notes:
    notes.append("類似度は、両方にデータがある領域だけで計算しています。")
if not len(rank_hit):
    notes.append(f"{name_b}は{name_a}が持つ領域のデータがそろっていないため、順位は表示しません。")
if notes:
    st.caption("※ " + "".join(notes))

# --- 領域ごとの比較
st.subheader("領域ごとの比較")
for tab, domain in zip(st.tabs(list(domains)), domains, strict=True):
    with tab:
        df = compare(scores, a, b, [domain])
        lacking = [
            n for n, col in [(name_a, "value_a"), (name_b, "value_b")] if df[col].isna().all()
        ]
        scale = SCALES[domain]
        if lacking:
            st.info(f"{'、'.join(lacking)}は「{domain}」のデータがないため、図は表示しません。")
        elif len(df) <= RADAR_MAX_ITEMS:
            st.plotly_chart(radar_chart(df, name_a, name_b, scale), config=PLOTLY_CONFIG)
        else:
            st.markdown(f"**差が大きい {TOP_DIFF_ITEMS} 項目**（全 {len(df)} 項目は下の表）")
            st.plotly_chart(diff_chart(df, name_a, name_b, scale), config=PLOTLY_CONFIG)
        st.caption(f"値: {scale['label']}（{scale['note']}）。就業者への調査の平均値です。")

        with st.expander(f"全項目の数値（{len(df)} 項目）"):
            st.dataframe(
                detail_table(df, name_a, name_b),
                hide_index=True,
                width="stretch",
                column_config={
                    c: st.column_config.NumberColumn(format="%.2f")
                    for c in [f"A: {name_a}", f"B: {name_b}", "差（B−A）"]
                },
            )

# --- 似ている職業
st.subheader("似ている職業")
tab_a, tab_b = st.tabs([f"A: {name_a}", f"B: {name_b}"])
with tab_a:
    similar_table(a, domains, names)
with tab_b:
    similar_table(b, domains, names)

# --- 計算方法と出典
with st.expander("計算方法"):
    st.markdown(
        """
- **値**: job tag の数値で、各職業の就業者に尋ねた回答の平均値です。尺度は領域ごとに異なります。
  - スキル: レベル 0〜7（8段階）。目安の文言が項目ごとに異なるため、
    項目どうしの値の高低は比べられません（同じ項目での職業どうしの比較はできます）。
  - 知識: 重要度 0〜5（6段階。0 は「仕事とは無関係」）
  - 興味: その職業にどの程度向いているか 1〜5（5段階）
  - 仕事価値観: 満足感の得やすさ 1〜5（5段階）

  出典: JILPT 資料シリーズ No.260（p.25、p.51）、No.310（p.62〜66）
- **類似度**: 2つの職業の「特徴」がどれだけ同じ向きかを表す値（−1〜1）。
  1. 領域ごとに、全職業の最小値を 0、最大値を 1 に揃える。
  2. 項目ごとに全職業の平均を引く。どの職業でも高い項目（例: 多くの職業で必要なスキル）は
     差がつかなくなる。
  3. 職業ごとに、領域内の平均を引く。全体的にレベルが高い（低い）ことは比べず、
     どの項目が相対的に高いか・低いかという「形」だけを残す。
     レベルの違いは、上の領域ごとのグラフで確認できます。
  4. 2つの職業のコサイン類似度を求める。項目数の多い領域に偏らないよう、
     各項目に 1/√(その領域の項目数) の重みを掛けています。

  1 に近いほど特徴が似ていて、0 は関係なし、マイナスは特徴が逆です。
  多くの組み合わせは 0 前後で、最も似ている職業でも 0.65〜0.95 程度です。
- **似ている職業**: 基準の職業がデータを持つ領域をすべて持つ職業だけを対象にしています。
- **無関係**: 元データの「無関係フラグ」。その職業の仕事には関係しない項目であることを
  示します（スキル・知識のみ）。
"""
    )

st.divider()
st.caption(
    "  \n".join(
        [
            "出典: 独立行政法人労働政策研究・研修機構（JILPT）作成 職業情報データベース",
            f"{source['title']} ver.{source['version']}"
            f"（{source['file']}、最終更新日 {source['last_updated']}）",
            f"職業情報提供サイト（job tag）より {source['downloaded']} にダウンロード",
            "（[https://shigoto.mhlw.go.jp/User/download](https://shigoto.mhlw.go.jp/User/download)）"
            "を加工して作成",
            "本アプリは個人が作成したもので、厚生労働省および労働政策研究・研修機構（JILPT）とは関係ありません。",
        ]
    )
)
