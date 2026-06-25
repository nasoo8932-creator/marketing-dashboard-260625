"""
마케팅 성과 대시보드
- Downloads 폴더의 YYYY-MM-DD_channel.csv + YYYY-MM-DD_appsflyer.csv 자동 스캔
- 날짜/캠페인/그룹/소재 기준 자동 조인
- 새 파일 추가 시 새로고침만 하면 자동 반영
"""
import streamlit as st
import pandas as pd
import altair as alt
from pathlib import Path
import re

st.set_page_config(
    page_title="마케팅 성과 대시보드",
    layout="wide",
    page_icon=":material/ads_click:",
)

# ── 상수 ──────────────────────────────────────────────────────────────────────

JOIN_KEYS = ["일", "캠페인", "그룹", "소재"]
DEFAULT_FOLDER = Path.home() / "Downloads"

CHANNEL_COLS = ["노출", "클릭", "비용", "회원가입", "구매", "구매매출"]
AF_COLS      = ["클릭", "회원가입", "구매", "구매매출"]

# ── 데이터 로드 & 조인 ────────────────────────────────────────────────────────

@st.cache_data(ttl=60)
def scan_and_load(folder: str) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """폴더에서 날짜별 CSV 전체 로드 후 concat."""
    p = Path(folder)
    ch_files = sorted(p.glob("*_channel.csv"))
    af_files = sorted(p.glob("*_appsflyer.csv"))

    def read_all(files):
        frames = []
        for f in files:
            try:
                df = pd.read_csv(f, encoding="utf-8-sig")
            except UnicodeDecodeError:
                df = pd.read_csv(f, encoding="cp949")
            frames.append(df)
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    ch = read_all(ch_files)
    af = read_all(af_files)

    dates = []
    if not ch.empty and "일" in ch.columns:
        ch["일"] = pd.to_datetime(ch["일"])
        dates = sorted(ch["일"].dt.date.unique().tolist())

    return ch, af, dates


@st.cache_data(ttl=60)
def build_joined(folder: str) -> pd.DataFrame:
    """channel + appsflyer 조인 후 파생 지표 생성."""
    ch, af, _ = scan_and_load(folder)

    if ch.empty:
        return pd.DataFrame()

    if af.empty:
        df = ch.copy()
    else:
        if "일" in af.columns:
            af["일"] = pd.to_datetime(af["일"])

        # 공통 컬럼 suffix 처리
        overlap = [c for c in af.columns if c in ch.columns and c not in JOIN_KEYS]
        af_renamed = af.rename(columns={c: f"{c}_AF" for c in overlap})

        df = ch.merge(af_renamed, on=JOIN_KEYS, how="left")

    # 파생 지표
    if "노출" in df.columns and "클릭" in df.columns:
        df["CTR(%)"] = (df["클릭"] / df["노출"].replace(0, pd.NA) * 100).round(2)
    if "클릭" in df.columns and "구매" in df.columns:
        df["CVR(%)"] = (df["구매"] / df["클릭"].replace(0, pd.NA) * 100).round(2)
    if "비용" in df.columns and "구매" in df.columns:
        df["CPA(원)"] = (df["비용"] / df["구매"].replace(0, pd.NA)).round(0)
    if "비용" in df.columns and "구매매출" in df.columns:
        df["ROAS(%)"] = (df["구매매출"] / df["비용"].replace(0, pd.NA) * 100).round(1)

    return df


# ── 사이드바 ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.header(":material/folder_open: 데이터 폴더")
    folder_input = st.text_input("폴더 경로", value=str(DEFAULT_FOLDER))

    if st.button(":material/refresh: 새로고침", type="primary"):
        st.cache_data.clear()

    st.divider()

    _, _, dates = scan_and_load(folder_input)

    if dates:
        st.caption(f"데이터 기간: {dates[0]} ~ {dates[-1]}  ({len(dates)}일)")
        date_range = st.date_input(
            "날짜 범위",
            value=(dates[0], dates[-1]),
            min_value=dates[0],
            max_value=dates[-1],
        )
    else:
        date_range = None

    st.divider()
    st.header(":material/tune: 필터")


# ── 데이터 로드 ───────────────────────────────────────────────────────────────

df_full = build_joined(folder_input)

if df_full.empty:
    st.title(":material/ads_click: 마케팅 성과 대시보드")
    st.warning(
        f"`{folder_input}` 폴더에서 `*_channel.csv` 파일을 찾지 못했습니다.  \n"
        "파일명 형식: `2025-01-01_channel.csv`, `2025-01-01_appsflyer.csv`"
    )
    st.stop()

# 날짜 필터
df = df_full.copy()
if date_range and len(date_range) == 2:
    start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
    df = df[(df["일"] >= start) & (df["일"] <= end)]

# 채널·캠페인 필터
with st.sidebar:
    if "채널" in df.columns:
        channels = sorted(df["채널"].dropna().unique())
        sel_ch = st.multiselect("채널", channels, default=channels)
        df = df[df["채널"].isin(sel_ch)]

    if "캠페인목적" in df.columns:
        purposes = sorted(df["캠페인목적"].dropna().unique())
        sel_pur = st.multiselect("캠페인 목적", purposes, default=purposes)
        df = df[df["캠페인목적"].isin(sel_pur)]

# ── 헤더 ─────────────────────────────────────────────────────────────────────

st.title(":material/ads_click: 마케팅 성과 대시보드")
if date_range and len(date_range) == 2:
    st.caption(f"{date_range[0]} ~ {date_range[1]} | {len(df):,}행")

# ── KPI ───────────────────────────────────────────────────────────────────────

def safe_sum(col): return int(df[col].sum()) if col in df.columns else None
def fmt_krw(v): return f"₩{v:,}" if v is not None else "-"
def fmt_pct(col):
    if col not in df.columns: return "-"
    num = df["구매매출"].sum() if "구매매출" in df.columns else 0
    den = df["비용"].sum() if "비용" in df.columns else 0
    return f"{num/den*100:.1f}%" if den else "-"

imp   = safe_sum("노출")
click = safe_sum("클릭")
cost  = safe_sum("비용")
sign  = safe_sum("회원가입")
pur   = safe_sum("구매")
rev   = safe_sum("구매매출")
ctr   = f"{click/imp*100:.2f}%" if imp and click else "-"
cvr   = f"{pur/click*100:.2f}%" if click and pur else "-"
cpa   = fmt_krw(int(cost/pur) if cost and pur else None)
roas  = fmt_pct("ROAS(%)")

with st.container(horizontal=True):
    st.metric("노출", f"{imp:,}" if imp else "-", border=True)
    st.metric("클릭", f"{click:,}" if click else "-", border=True)
    st.metric("비용", fmt_krw(cost), border=True)
    st.metric("CTR", ctr, border=True)
    st.metric("회원가입", f"{sign:,}" if sign else "-", border=True)
    st.metric("구매", f"{pur:,}" if pur else "-", border=True)
    st.metric("CVR", cvr, border=True)
    st.metric("CPA", cpa, border=True)
    st.metric("매출", fmt_krw(rev), border=True)
    st.metric("ROAS", roas, border=True)

st.divider()

# ── 탭 ────────────────────────────────────────────────────────────────────────

tab_trend, tab_channel, tab_campaign, tab_creative, tab_raw = st.tabs([
    ":material/timeline: 일별 트렌드",
    ":material/pie_chart: 채널별",
    ":material/campaign: 캠페인별",
    ":material/image: 소재별",
    ":material/dataset: 원본 데이터",
])

# ── 탭1: 일별 트렌드 ──────────────────────────────────────────────────────────

with tab_trend:
    metric_options = [c for c in ["비용", "클릭", "노출", "구매", "구매매출", "회원가입", "ROAS(%)", "CPA(원)", "CVR(%)"] if c in df.columns]
    sel_metric = st.selectbox("지표 선택", metric_options, key="trend_metric")

    daily = df.groupby("일")[sel_metric].sum().reset_index()

    col1, col2 = st.columns([3, 1])
    with col1:
        with st.container(border=True):
            chart = (
                alt.Chart(daily)
                .mark_area(line=True, color="#5B8FF9", opacity=0.15)
                .encode(
                    x=alt.X("일:T", title="날짜"),
                    y=alt.Y(f"{sel_metric}:Q", title=sel_metric),
                    tooltip=["일:T", alt.Tooltip(f"{sel_metric}:Q", format=",")],
                )
                .properties(height=300)
            )
            st.altair_chart(chart)

    with col2:
        with st.container(border=True):
            st.markdown("**기간 합계**")
            st.metric(sel_metric, f"{daily[sel_metric].sum():,.0f}")
            st.metric("일평균", f"{daily[sel_metric].mean():,.1f}")
            st.metric("최대", f"{daily[sel_metric].max():,.0f}")
            st.metric("최소", f"{daily[sel_metric].min():,.0f}")

    # 채널별 트렌드
    if "채널" in df.columns:
        with st.container(border=True):
            st.markdown(f"**채널별 {sel_metric} 추이**")
            daily_ch = df.groupby(["일", "채널"])[sel_metric].sum().reset_index()
            line = (
                alt.Chart(daily_ch)
                .mark_line(point=True)
                .encode(
                    x=alt.X("일:T", title="날짜"),
                    y=alt.Y(f"{sel_metric}:Q", title=sel_metric),
                    color=alt.Color("채널:N"),
                    tooltip=["일:T", "채널:N", alt.Tooltip(f"{sel_metric}:Q", format=",")],
                )
                .properties(height=260)
                .interactive()
            )
            st.altair_chart(line)

# ── 탭2: 채널별 ────────────────────────────────────────────────────────────────

with tab_channel:
    if "채널" not in df.columns:
        st.info("채널 컬럼이 없습니다.")
    else:
        num_cols = [c for c in ["노출", "클릭", "비용", "회원가입", "구매", "구매매출"] if c in df.columns]
        ch_agg = df.groupby("채널")[num_cols].sum()

        if "비용" in ch_agg.columns and "구매매출" in ch_agg.columns:
            ch_agg["ROAS(%)"] = (ch_agg["구매매출"] / ch_agg["비용"].replace(0, pd.NA) * 100).round(1)
        if "비용" in ch_agg.columns and "구매" in ch_agg.columns:
            ch_agg["CPA(원)"] = (ch_agg["비용"] / ch_agg["구매"].replace(0, pd.NA)).round(0)
        if "클릭" in ch_agg.columns and "구매" in ch_agg.columns:
            ch_agg["CVR(%)"] = (ch_agg["구매"] / ch_agg["클릭"].replace(0, pd.NA) * 100).round(2)

        ch_agg = ch_agg.reset_index()

        col1, col2 = st.columns(2)
        with col1:
            with st.container(border=True):
                st.markdown("**채널별 비용**")
                pie = (
                    alt.Chart(ch_agg)
                    .mark_arc(innerRadius=60)
                    .encode(
                        theta=alt.Theta("비용:Q"),
                        color=alt.Color("채널:N"),
                        tooltip=["채널", alt.Tooltip("비용:Q", format=",")],
                    )
                    .properties(height=260)
                )
                st.altair_chart(pie)

        with col2:
            with st.container(border=True):
                st.markdown("**채널별 ROAS**")
                if "ROAS(%)" in ch_agg.columns:
                    roas_bar = (
                        alt.Chart(ch_agg)
                        .mark_bar()
                        .encode(
                            x=alt.X("ROAS(%):Q", title="ROAS (%)"),
                            y=alt.Y("채널:N", sort="-x"),
                            color=alt.Color("채널:N", legend=None),
                            tooltip=["채널", "ROAS(%)"],
                        )
                        .properties(height=260)
                    )
                    st.altair_chart(roas_bar)

        with st.container(border=True):
            st.markdown("**채널별 종합 성과표**")
            st.dataframe(
                ch_agg.set_index("채널"),
                column_config={
                    "비용":      st.column_config.NumberColumn(format="₩%d"),
                    "구매매출":  st.column_config.NumberColumn(format="₩%d"),
                    "ROAS(%)":   st.column_config.NumberColumn(format="%.1f%%"),
                    "CPA(원)":   st.column_config.NumberColumn(format="₩%d"),
                    "CVR(%)":    st.column_config.NumberColumn(format="%.2f%%"),
                },
            )

# ── 탭3: 캠페인별 ─────────────────────────────────────────────────────────────

with tab_campaign:
    group_by = "캠페인목적" if "캠페인목적" in df.columns else "캠페인"
    num_cols = [c for c in ["노출", "클릭", "비용", "회원가입", "구매", "구매매출"] if c in df.columns]
    cmp_agg = df.groupby(group_by)[num_cols].sum().reset_index()

    if "비용" in cmp_agg.columns and "구매매출" in cmp_agg.columns:
        cmp_agg["ROAS(%)"] = (cmp_agg["구매매출"] / cmp_agg["비용"].replace(0, pd.NA) * 100).round(1)
    if "비용" in cmp_agg.columns and "구매" in cmp_agg.columns:
        cmp_agg["CPA(원)"] = (cmp_agg["비용"] / cmp_agg["구매"].replace(0, pd.NA)).round(0)

    sel_cmp_metric = st.selectbox("비교 지표", ["비용", "구매매출", "구매", "ROAS(%)", "CPA(원)"], key="cmp_metric")

    with st.container(border=True):
        bar = (
            alt.Chart(cmp_agg)
            .mark_bar()
            .encode(
                x=alt.X(f"{sel_cmp_metric}:Q", title=sel_cmp_metric),
                y=alt.Y(f"{group_by}:N", sort="-x"),
                color=alt.Color(f"{group_by}:N", legend=None),
                tooltip=[group_by, alt.Tooltip(f"{sel_cmp_metric}:Q", format=",")],
            )
            .properties(height=max(200, len(cmp_agg) * 36))
        )
        st.altair_chart(bar)

    with st.container(border=True):
        st.markdown("**캠페인 성과표**")
        st.dataframe(
            cmp_agg.sort_values("비용", ascending=False) if "비용" in cmp_agg.columns else cmp_agg,
            hide_index=True,
            column_config={
                "비용":      st.column_config.NumberColumn(format="₩%d"),
                "구매매출":  st.column_config.NumberColumn(format="₩%d"),
                "ROAS(%)":   st.column_config.NumberColumn(format="%.1f%%"),
                "CPA(원)":   st.column_config.NumberColumn(format="₩%d"),
            },
        )

# ── 탭4: 소재별 ────────────────────────────────────────────────────────────────

with tab_creative:
    num_cols = [c for c in ["노출", "클릭", "비용", "회원가입", "구매", "구매매출"] if c in df.columns]
    cr_agg = df.groupby("소재")[num_cols].sum().reset_index()

    if "비용" in cr_agg.columns and "구매매출" in cr_agg.columns:
        cr_agg["ROAS(%)"] = (cr_agg["구매매출"] / cr_agg["비용"].replace(0, pd.NA) * 100).round(1)
    if "비용" in cr_agg.columns and "구매" in cr_agg.columns:
        cr_agg["CPA(원)"] = (cr_agg["비용"] / cr_agg["구매"].replace(0, pd.NA)).round(0)
    if "클릭" in cr_agg.columns and "노출" in cr_agg.columns:
        cr_agg["CTR(%)"] = (cr_agg["클릭"] / cr_agg["노출"].replace(0, pd.NA) * 100).round(2)

    sel_cr_metric = st.selectbox("정렬 기준", ["ROAS(%)", "구매매출", "CPA(원)", "CTR(%)", "비용"], key="cr_metric")

    with st.container(border=True):
        top_n = cr_agg.nlargest(15, sel_cr_metric) if sel_cr_metric in cr_agg.columns else cr_agg.head(15)
        bar = (
            alt.Chart(top_n)
            .mark_bar(color="#5B8FF9")
            .encode(
                x=alt.X(f"{sel_cr_metric}:Q"),
                y=alt.Y("소재:N", sort="-x"),
                tooltip=["소재", alt.Tooltip(f"{sel_cr_metric}:Q", format=",")],
            )
            .properties(height=max(250, len(top_n) * 28))
        )
        st.altair_chart(bar)

    with st.container(border=True):
        st.markdown("**소재 성과표 (상위 30)**")
        display_cols = ["소재"] + [c for c in ["비용", "클릭", "구매", "구매매출", "CTR(%)", "ROAS(%)", "CPA(원)"] if c in cr_agg.columns]
        st.dataframe(
            cr_agg[display_cols].nlargest(30, sel_cr_metric) if sel_cr_metric in cr_agg.columns else cr_agg[display_cols].head(30),
            hide_index=True,
            column_config={
                "비용":      st.column_config.NumberColumn(format="₩%d"),
                "구매매출":  st.column_config.NumberColumn(format="₩%d"),
                "ROAS(%)":   st.column_config.NumberColumn(format="%.1f%%"),
                "CPA(원)":   st.column_config.NumberColumn(format="₩%d"),
                "CTR(%)":    st.column_config.NumberColumn(format="%.2f%%"),
            },
        )

# ── 탭5: 원본 데이터 ──────────────────────────────────────────────────────────

with tab_raw:
    with st.container(border=True):
        st.subheader(f"조인된 데이터 ({len(df):,}행)")
        st.dataframe(df, hide_index=True)
        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            ":material/download: CSV 다운로드",
            data=csv,
            file_name="marketing_joined.csv",
            mime="text/csv",
        )
