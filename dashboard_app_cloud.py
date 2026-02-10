"""
AI剧本审核数据可视化看板 - 云端部署版
使用 Streamlit secrets 管理敏感信息
"""

import streamlit as st
import mysql.connector
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import json
from collections import Counter
import numpy as np

# ==========================================
# 页面配置
# ==========================================
st.set_page_config(
    page_title="AI剧本审核数据看板",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# 数据库配置（从 Streamlit secrets 读取）
# ==========================================
DB_CONFIG = {
    'host': st.secrets["database"]["host"],
    'port': st.secrets["database"]["port"],
    'user': st.secrets["database"]["user"],
    'password': st.secrets["database"]["password"],
    'database': st.secrets["database"]["database"],
    'connect_timeout': 30
}

# ==========================================
# 数据获取函数
# ==========================================

@st.cache_data(ttl=600)
def fetch_data_by_range(start_time, end_time, filter_pass=False):
    """根据时间范围获取数据"""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor(dictionary=True)

        pass_filter = "AND (action_suggest IS NULL OR LOWER(action_suggest) != 'pass')" if filter_pass else ""

        query = f"""
            SELECT issues
            FROM script_review_records
            WHERE category = 'SCRIPT'
            AND created_at >= '{start_time}'
            AND created_at < '{end_time}'
            AND issues IS NOT NULL
            {pass_filter};
        """

        cursor.execute(query)
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        all_categories = []
        for row in rows:
            try:
                issues_list = json.loads(row['issues'])
                if isinstance(issues_list, list):
                    for issue in issues_list:
                        cat = issue.get('category')
                        if cat:
                            all_categories.append(cat)
            except:
                continue

        counts = Counter(all_categories)
        df = pd.DataFrame(counts.items(), columns=['标签', '数量'])
        df = df.sort_values(by='数量', ascending=False).reset_index(drop=True)
        return df

    except Exception as e:
        st.error(f"数据获取失败：{str(e)}")
        return pd.DataFrame()


@st.cache_data(ttl=600)
def fetch_weekly_trend(weeks=8, filter_pass=False):
    """获取多周趋势数据"""
    today = datetime.now()
    days_to_last_thursday = (today.weekday() - 3) % 7
    current_cycle_start = (today - timedelta(days=days_to_last_thursday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    weekly_data = []

    for i in range(weeks):
        week_end = current_cycle_start - timedelta(days=7 * i)
        week_start = week_end - timedelta(days=7)

        df = fetch_data_by_range(
            week_start.strftime('%Y-%m-%d %H:%M:%S'),
            week_end.strftime('%Y-%m-%d %H:%M:%S'),
            filter_pass
        )

        df['周期'] = f"{week_start.strftime('%m-%d')} 至 {week_end.strftime('%m-%d')}"
        df['周序号'] = weeks - i - 1
        df['开始日期'] = week_start
        weekly_data.append(df)

    if weekly_data:
        result = pd.concat(weekly_data, ignore_index=True)
        result = result.sort_values('周序号').reset_index(drop=True)
        return result
    else:
        return pd.DataFrame()


# ==========================================
# 图表绘制函数
# ==========================================

def plot_donut_chart(df, title="标签占比分析"):
    """甜甜圈图"""
    df_top = df.head(10)
    fig = go.Figure(data=[go.Pie(
        labels=df_top['标签'],
        values=df_top['数量'],
        hole=.4,
        textinfo='label+percent',
        textposition='outside',
        marker=dict(colors=px.colors.sequential.RdBu)
    )])
    fig.update_layout(title=title, height=500, showlegend=True)
    return fig


def plot_dual_week_comparison(df1, df2, date1_str, date2_str):
    """双周对比折线图"""
    df_merged = pd.merge(df1, df2, on='标签', how='outer', suffixes=('_1', '_2')).fillna(0)
    top_10_tags = df2.nlargest(10, '数量')['标签'].tolist()
    df_plot = df_merged[df_merged['标签'].isin(top_10_tags)]

    tags = df_plot['标签'].tolist()
    vals_1 = df_plot['数量_1'].tolist()
    vals_2 = df_plot['数量_2'].tolist()

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=tags, y=vals_1, mode='lines+markers+text',
        name=f'时段1 ({date1_str})',
        line=dict(color='#3498db', width=2),
        text=[f'{int(v)}' for v in vals_1],
        textposition='top center'
    ))
    fig.add_trace(go.Scatter(
        x=tags, y=vals_2, mode='lines+markers+text',
        name=f'时段2 ({date2_str})',
        line=dict(color='#e74c3c', width=3),
        text=[f'{int(v)}' for v in vals_2],
        textposition='top center'
    ))
    fig.update_layout(title='TOP 10 标签双周对比', height=500, hovermode='x unified')
    return fig


def plot_volatility_bar(df1, df2):
    """波动率柱状图"""
    df_merged = pd.merge(df1, df2, on='标签', how='outer', suffixes=('_1', '_2')).fillna(0)
    df_filtered = df_merged[df_merged['数量_2'] >= 5].copy()

    def calc_rate(row):
        if row['数量_1'] == 0:
            return 1.0
        return (row['数量_2'] - row['数量_1']) / row['数量_1']

    df_filtered['波动率'] = df_filtered.apply(calc_rate, axis=1)
    df_filtered['变动数'] = df_filtered['数量_2'] - df_filtered['数量_1']
    df_filtered['波动率绝对值'] = df_filtered['波动率'].abs()
    df_top = df_filtered.nlargest(10, '波动率绝对值')

    tags = df_top['标签'].tolist()
    rates = df_top['波动率'].tolist()
    diffs = df_top['变动数'].tolist()
    colors = ['#e74c3c' if r > 0 else '#2ecc71' for r in rates]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=tags, y=rates, marker=dict(color=colors),
        text=[f'{r:.1%}<br>({int(d):+d})' for r, d in zip(rates, diffs)],
        textposition='outside'
    ))
    fig.update_layout(title='高频标签波动率分析', height=500)
    return fig


def plot_weekly_trend_optimized(df_trend, selected_tags=None, top_n=10):
    """周环比趋势图"""
    if selected_tags is None:
        top_tags = df_trend.groupby('标签')['数量'].sum().nlargest(top_n).index.tolist()
    else:
        top_tags = selected_tags

    df_filtered = df_trend[df_trend['标签'].isin(top_tags)].copy()
    df_filtered = df_filtered.sort_values(['周序号', '标签'])
    week_order = df_trend[['周期', '周序号']].drop_duplicates().sort_values('周序号')['周期'].tolist()

    fig = px.line(df_filtered, x='周期', y='数量', color='标签', markers=True, title='周环比趋势图')
    fig.update_layout(height=500, hovermode='x unified')
    fig.update_xaxes(categoryorder='array', categoryarray=week_order)
    return fig


def plot_heatmap_optimized(df_trend, top_n=15):
    """标签热力图"""
    top_tags = df_trend.groupby('标签')['数量'].sum().nlargest(top_n).index.tolist()
    df_filtered = df_trend[df_trend['标签'].isin(top_tags)]

    pivot_df = df_filtered.pivot_table(index='标签', columns='周期', values='数量', fill_value=0)
    week_order_map = df_trend[['周期', '周序号']].drop_duplicates().set_index('周期')['周序号'].to_dict()
    sorted_cols = sorted(pivot_df.columns, key=lambda x: week_order_map.get(x, 999))
    pivot_df = pivot_df[sorted_cols]

    fig = px.imshow(pivot_df, labels=dict(x="周期", y="标签", color="数量"),
                    color_continuous_scale='YlOrRd', title=f'标签热力图 (TOP {top_n})', aspect='auto')
    fig.update_layout(height=600)
    return fig


# ==========================================
# 主界面
# ==========================================

def main():
    st.title("📊 AI剧本审核数据可视化看板")
    st.markdown("---")

    with st.sidebar:
        st.header("⚙️ 数据配置")
        filter_pass = st.checkbox("只看非Pass数据", value=False)
        st.markdown("---")

        time_mode = st.radio("时间选择模式", ["快速选择（本周vs上周）", "自定义时间范围"], index=0)

        if time_mode == "快速选择（本周vs上周）":
            today = datetime.now()
            days_to_last_thursday = (today.weekday() - 3) % 7
            current_cycle_start = (today - timedelta(days=days_to_last_thursday)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            current_cycle_end = current_cycle_start + timedelta(days=7)
            last_cycle_start = current_cycle_start - timedelta(days=7)
            last_cycle_end = current_cycle_start

            range1_start = last_cycle_start
            range1_end = last_cycle_end
            range2_start = current_cycle_start
            range2_end = current_cycle_end

            st.info(f"上周：{range1_start.strftime('%Y-%m-%d')} 至 {range1_end.strftime('%Y-%m-%d')}")
            st.info(f"本周：{range2_start.strftime('%Y-%m-%d')} 至 {range2_end.strftime('%Y-%m-%d')}")
        else:
            st.subheader("时段1")
            col1, col2 = st.columns(2)
            with col1:
                range1_start = st.date_input("开始", value=datetime.now() - timedelta(days=14))
            with col2:
                range1_end = st.date_input("结束", value=datetime.now() - timedelta(days=7))

            st.subheader("时段2")
            col3, col4 = st.columns(2)
            with col3:
                range2_start = st.date_input("开始", value=datetime.now() - timedelta(days=7), key='r2s')
            with col4:
                range2_end = st.date_input("结束", value=datetime.now(), key='r2e')

            range1_start = datetime.combine(range1_start, datetime.min.time())
            range1_end = datetime.combine(range1_end, datetime.min.time())
            range2_start = datetime.combine(range2_start, datetime.min.time())
            range2_end = datetime.combine(range2_end, datetime.min.time())

        st.markdown("---")
        st.subheader("图表配置")
        top_n = st.slider("排行榜数量", 5, 30, 10, 5)
        trend_weeks = st.slider("趋势图周数", 4, 12, 8)

        st.markdown("---")
        if st.button("🔄 刷新", width='stretch'):
            st.cache_data.clear()
            st.rerun()

    date1_str = f"{range1_start.strftime('%m-%d')} 至 {range1_end.strftime('%m-%d')}"
    date2_str = f"{range2_start.strftime('%m-%d')} 至 {range2_end.strftime('%m-%d')}"

    st.header("📈 数据概览")

    with st.spinner("加载中..."):
        df1 = fetch_data_by_range(range1_start.strftime('%Y-%m-%d %H:%M:%S'),
                                  range1_end.strftime('%Y-%m-%d %H:%M:%S'), filter_pass)
        df2 = fetch_data_by_range(range2_start.strftime('%Y-%m-%d %H:%M:%S'),
                                  range2_end.strftime('%Y-%m-%d %H:%M:%S'), filter_pass)
        df_trend = fetch_weekly_trend(weeks=trend_weeks, filter_pass=filter_pass)

    if df1.empty and df2.empty:
        st.error("⚠️ 无数据")
        return

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("时段1", f"{df1['数量'].sum() if not df1.empty else 0:,}")
    with col2:
        st.metric("时段2", f"{df2['数量'].sum() if not df2.empty else 0:,}")
    with col3:
        total1 = df1['数量'].sum() if not df1.empty else 0
        total2 = df2['数量'].sum() if not df2.empty else 0
        change = total2 - total1
        change_pct = (change / total1 * 100) if total1 > 0 else 0
        st.metric("环比", f"{change:+,}", f"{change_pct:+.1f}%")
    with col4:
        st.metric("标签数", len(set(df1['标签'].tolist() + df2['标签'].tolist())))

    st.markdown("---")

    tab1, tab2, tab3, tab4, tab5 = st.tabs(["📊 双周对比", "🎯 波动率", "🍩 占比", "📈 趋势", "🔥 热力图"])

    with tab1:
        st.subheader("TOP 10 标签双周对比")
        st.caption(f"时段1：{date1_str}  |  时段2：{date2_str}")
        if not df1.empty and not df2.empty:
            st.plotly_chart(plot_dual_week_comparison(df1, df2, date1_str, date2_str), width='stretch')
        else:
            st.warning("需要两个时段都有数据")

    with tab2:
        st.subheader("波动率分析")
        if not df1.empty and not df2.empty:
            st.plotly_chart(plot_volatility_bar(df1, df2), width='stretch')
        else:
            st.warning("需要两个时段都有数据")

    with tab3:
        st.subheader("占比分析")
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown(f"##### 时段1：{date1_str}")
            if not df1.empty:
                st.plotly_chart(plot_donut_chart(df1, "时段1"), width='stretch')
            else:
                st.warning("无数据")
        with col_b:
            st.markdown(f"##### 时段2：{date2_str}")
            if not df2.empty:
                st.plotly_chart(plot_donut_chart(df2, "时段2"), width='stretch')
            else:
                st.warning("无数据")

    with tab4:
        st.subheader("周环比趋势")
        if not df_trend.empty:
            all_tags = df_trend['标签'].unique().tolist()
            default_tags = df_trend.groupby('标签')['数量'].sum().nlargest(10).index.tolist()
            selected_tags = st.multiselect("选择标签", all_tags, default_tags)
            if selected_tags:
                st.plotly_chart(plot_weekly_trend_optimized(df_trend, selected_tags), width='stretch')
            else:
                st.info("请至少选择一个标签")
        else:
            st.warning("无数据")

    with tab5:
        st.subheader("标签热力图")
        if not df_trend.empty:
            st.plotly_chart(plot_heatmap_optimized(df_trend, 15), width='stretch')
        else:
            st.warning("无数据")


if __name__ == "__main__":
    main()
