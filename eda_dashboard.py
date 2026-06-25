import streamlit as st
import pandas as pd
import altair as alt
import numpy as np
from pathlib import Path

st.set_page_config(page_title="EDA 대시보드", layout="wide", page_icon=":material/analytics:")

st.title(":material/analytics: EDA 대시보드")
st.caption("CSV 또는 Excel 파일을 업로드하거나, 기본 샘플 데이터를 사용하세요.")

# ── 데이터 로드 ──────────────────────────────────────────────────────────────

DEFAULT_FILE = Path(__file__).parent / "네이버_뷰티디바이스_제품리스트_260624.xlsx"

with st.sidebar:
    st.header(":material/upload_file: 데이터 불러오기")
    uploaded = st.file_uploader("CSV / Excel 업로드", type=["csv", "xlsx", "xls"])

    if uploaded is None and DEFAULT_FILE.exists():
        st.info("기본 파일 사용 중: 네이버 뷰티디바이스 제품리스트")

    st.divider()
    st.header(":material/tune: 분석 설정")


@st.cache_data
def load_file(file) -> pd.DataFrame:
    name = file.name if hasattr(file, "name") else str(file)
    if str(name).endswith(".csv"):
        return pd.read_csv(file)
    return pd.read_excel(file)


@st.cache_data
def load_default(path: Path) -> pd.DataFrame:
    return pd.read_excel(path)


if uploaded:
    df = load_file(uploaded)
elif DEFAULT_FILE.exists():
    df = load_default(DEFAULT_FILE)
else:
    st.warning("파일을 업로드하거나 기본 데이터 파일을 확인하세요.")
    st.stop()

# ── 컬럼 분류 ─────────────────────────────────────────────────────────────────

num_cols = df.select_dtypes(include="number").columns.tolist()
cat_cols = df.select_dtypes(exclude="number").columns.tolist()

# ── 사이드바 필터 ─────────────────────────────────────────────────────────────

with st.sidebar:
    if cat_cols:
        filter_col = st.selectbox("카테고리 필터 기준 컬럼", ["(없음)"] + cat_cols)
        if filter_col != "(없음)":
            unique_vals = df[filter_col].dropna().unique().tolist()
            selected_vals = st.multiselect(f"{filter_col} 선택", unique_vals, default=unique_vals)
            df = df[df[filter_col].isin(selected_vals)]

# ── KPI ───────────────────────────────────────────────────────────────────────

total_rows, total_cols = df.shape
missing_cells = int(df.isnull().sum().sum())
missing_pct = missing_cells / max(total_rows * total_cols, 1) * 100
dup_rows = int(df.duplicated().sum())

with st.container(horizontal=True):
    st.metric("총 행 수", f"{total_rows:,}", border=True)
    st.metric("총 컬럼 수", f"{total_cols:,}", border=True)
    st.metric("결측값", f"{missing_cells:,}", f"{missing_pct:.1f}%", border=True)
    st.metric("중복 행", f"{dup_rows:,}", border=True)
    if num_cols:
        st.metric("수치 컬럼", len(num_cols), border=True)
        st.metric("범주 컬럼", len(cat_cols), border=True)

st.divider()

# ── 탭 구성 ───────────────────────────────────────────────────────────────────

tab_overview, tab_dist, tab_corr, tab_cat, tab_raw = st.tabs([
    ":material/table_chart: 데이터 미리보기",
    ":material/bar_chart: 분포 분석",
    ":material/join: 상관관계",
    ":material/label: 범주 분석",
    ":material/dataset: 원본 데이터",
])

# ── 탭1: 개요 ─────────────────────────────────────────────────────────────────

with tab_overview:
    col1, col2 = st.columns(2)

    with col1:
        with st.container(border=True):
            st.subheader("기술 통계")
            if num_cols:
                st.dataframe(df[num_cols].describe().T.round(2), hide_index=False)
            else:
                st.info("수치형 컬럼이 없습니다.")

    with col2:
        with st.container(border=True):
            st.subheader("컬럼 정보")
            info_df = pd.DataFrame({
                "컬럼": df.columns,
                "타입": df.dtypes.astype(str).values,
                "결측수": df.isnull().sum().values,
                "결측율": (df.isnull().mean() * 100).round(1).astype(str) + "%",
                "유니크값": df.nunique().values,
            })
            st.dataframe(info_df, hide_index=True)

# ── 탭2: 분포 분석 ────────────────────────────────────────────────────────────

with tab_dist:
    if not num_cols:
        st.info("수치형 컬럼이 없어 분포 분석을 표시할 수 없습니다.")
    else:
        selected_num = st.selectbox("분석할 수치 컬럼", num_cols, key="dist_col")
        series = df[selected_num].dropna()

        col1, col2 = st.columns(2)

        with col1:
            with st.container(border=True):
                st.markdown(f"**{selected_num} — 히스토그램**")
                hist_data = pd.DataFrame({selected_num: series})
                chart = (
                    alt.Chart(hist_data)
                    .mark_bar(color="#5B8FF9")
                    .encode(
                        alt.X(f"{selected_num}:Q", bin=alt.Bin(maxbins=30), title=selected_num),
                        alt.Y("count()", title="빈도"),
                        tooltip=[alt.Tooltip(f"{selected_num}:Q", bin=True), "count()"],
                    )
                )
                st.altair_chart(chart)

        with col2:
            with st.container(border=True):
                st.markdown(f"**{selected_num} — 박스플롯**")
                box_chart = (
                    alt.Chart(pd.DataFrame({selected_num: series}))
                    .mark_boxplot(color="#5B8FF9", size=60)
                    .encode(
                        alt.Y(f"{selected_num}:Q", title=selected_num),
                    )
                    .properties(height=300)
                )
                st.altair_chart(box_chart)

        with st.container(border=True):
            st.markdown(f"**{selected_num} — 요약 통계**")
            stats = series.describe()
            with st.container(horizontal=True):
                st.metric("평균", f"{stats['mean']:.2f}", border=True)
                st.metric("중앙값", f"{series.median():.2f}", border=True)
                st.metric("표준편차", f"{stats['std']:.2f}", border=True)
                st.metric("최솟값", f"{stats['min']:.2f}", border=True)
                st.metric("최댓값", f"{stats['max']:.2f}", border=True)

# ── 탭3: 상관관계 ─────────────────────────────────────────────────────────────

with tab_corr:
    if len(num_cols) < 2:
        st.info("상관관계 분석에는 수치형 컬럼이 2개 이상 필요합니다.")
    else:
        corr = df[num_cols].corr().round(2)
        corr_long = corr.reset_index().melt(id_vars="index")
        corr_long.columns = ["변수1", "변수2", "상관계수"]

        with st.container(border=True):
            st.subheader("상관계수 히트맵")
            heatmap = (
                alt.Chart(corr_long)
                .mark_rect()
                .encode(
                    x=alt.X("변수1:O", sort=num_cols),
                    y=alt.Y("변수2:O", sort=num_cols),
                    color=alt.Color(
                        "상관계수:Q",
                        scale=alt.Scale(scheme="redblue", domain=[-1, 1]),
                        legend=alt.Legend(title="r"),
                    ),
                    tooltip=["변수1", "변수2", "상관계수"],
                )
                .properties(height=400)
            )
            text = heatmap.mark_text(fontSize=11).encode(
                text=alt.Text("상관계수:Q", format=".2f"),
                color=alt.condition(
                    "abs(datum['상관계수']) > 0.6",
                    alt.value("white"),
                    alt.value("black"),
                ),
            )
            st.altair_chart(heatmap + text)

        if len(num_cols) >= 2:
            with st.container(border=True):
                st.subheader("산점도")
                c1, c2 = st.columns(2)
                with c1:
                    x_col = st.selectbox("X축", num_cols, key="scatter_x")
                with c2:
                    y_col = st.selectbox("Y축", num_cols, index=min(1, len(num_cols)-1), key="scatter_y")

                color_col = None
                if cat_cols:
                    color_col = st.selectbox("색상 기준 (선택)", ["(없음)"] + cat_cols, key="scatter_color")
                    if color_col == "(없음)":
                        color_col = None

                scatter_data = df[[x_col, y_col] + ([color_col] if color_col else [])].dropna()
                encode = dict(
                    x=alt.X(f"{x_col}:Q"),
                    y=alt.Y(f"{y_col}:Q"),
                    tooltip=[x_col, y_col] + ([color_col] if color_col else []),
                )
                if color_col:
                    encode["color"] = alt.Color(f"{color_col}:N")

                scatter = (
                    alt.Chart(scatter_data)
                    .mark_circle(size=60, opacity=0.7)
                    .encode(**encode)
                    .properties(height=350)
                    .interactive()
                )
                st.altair_chart(scatter)

# ── 탭4: 범주 분석 ────────────────────────────────────────────────────────────

with tab_cat:
    if not cat_cols:
        st.info("범주형 컬럼이 없습니다.")
    else:
        selected_cat = st.selectbox("분석할 범주 컬럼", cat_cols, key="cat_col")
        vc = df[selected_cat].value_counts().reset_index()
        vc.columns = [selected_cat, "count"]
        vc["비율"] = (vc["count"] / vc["count"].sum() * 100).round(1).astype(str) + "%"

        col1, col2 = st.columns([3, 2])

        with col1:
            with st.container(border=True):
                st.markdown(f"**{selected_cat} — 빈도 막대차트**")
                bar = (
                    alt.Chart(vc.head(30))
                    .mark_bar(color="#5B8FF9")
                    .encode(
                        x=alt.X("count:Q", title="빈도"),
                        y=alt.Y(f"{selected_cat}:N", sort="-x", title=selected_cat),
                        tooltip=[selected_cat, "count", "비율"],
                    )
                    .properties(height=max(200, len(vc.head(30)) * 25))
                )
                st.altair_chart(bar)

        with col2:
            with st.container(border=True):
                st.markdown(f"**{selected_cat} — 빈도표**")
                st.dataframe(vc, hide_index=True)

# ── 탭5: 원본 데이터 ──────────────────────────────────────────────────────────

with tab_raw:
    with st.container(border=True):
        st.subheader(f"원본 데이터 ({total_rows:,}행 × {total_cols:,}열)")
        st.dataframe(df, hide_index=True)
        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            ":material/download: CSV 다운로드",
            data=csv,
            file_name="eda_export.csv",
            mime="text/csv",
        )
