"""AI recruitment dashboard: run with python -m streamlit run app.py."""
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

BASE = Path(__file__).resolve().parent / 'results'
st.set_page_config(page_title='AI 招聘需求分析', layout='wide')

FILES = ['analysis_report', 'role_stats', 'country_stats', 'role_country_stats',
         'skill_overall', 'role_skill_stats', 'education_stats', 'experience_stats',
         'stage_stats', 'stage_skill_stats', 'us_salary_stats']

@st.cache_data
def load_data():
    return {name: pd.read_csv(BASE / f'{name}.csv', encoding='utf-8-sig') for name in FILES}

try:
    data = load_data()
except (FileNotFoundError, pd.errors.ParserError) as exc:
    st.error(f'无法读取统计结果，请检查 app.py 同级的 results 文件夹：{exc}')
    st.stop()

roles = data['role_stats'].copy()
report = data['analysis_report'].set_index('metric')['value'].to_dict()
total = int(report['jobs'])
role_names = {
    'Data Engineering (AI/ML)': '数据工程（AI/ML）', 'Artificial Intelligence': '人工智能',
    'Data Science': '数据科学', 'Machine Learning': '机器学习', 'AI Research': 'AI研究',
    'Agentic AI': '智能体AI', 'AI Product': 'AI产品', 'MLOps': 'MLOps',
    'Large Language Models': '大语言模型', 'Generative AI': '生成式AI', 'Robotics AI': '机器人AI',
    'Computer Vision': '计算机视觉', 'Responsible AI': '负责任AI', 'NLP': '自然语言处理',
    'AI Evaluation': 'AI评估', 'Deep Learning': '深度学习', 'Speech and Audio AI': '语音与音频AI',
}
stage_names = {'Intern/Entry': '实习及初级', 'Other stated level': '其他已知级别', 'Unknown': '未知'}
country_names = {'United States': '美国', 'India': '印度', 'United Kingdom': '英国', 'Germany': '德国',
                 'Canada': '加拿大', 'France': '法国', 'Singapore': '新加坡', 'Poland': '波兰',
                 'Spain': '西班牙', 'Netherlands': '荷兰', 'Portugal': '葡萄牙', 'China': '中国',
                 'Unknown': '未知'}
edu_names = {'Unknown': '未知', 'highschool': '高中', 'associate': '副学士', 'bachelor': '学士',
             'master': '硕士', 'phd': '博士'}

def translated(series, mapping):
    return series.map(mapping).fillna(series)

def horizontal(frame, name, value, title, labels=None, hover=None):
    frame = frame.sort_values(value, ascending=True)
    fig = px.bar(frame, x=value, y=name, orientation='h', title=title,
                 labels=labels or {}, hover_data=hover or [])
    fig.update_layout(height=max(330, len(frame) * 28 + 130), margin=dict(l=10, r=20, t=55, b=30))
    st.plotly_chart(fig, use_container_width=True)

st.title('人工智能行业招聘需求与技能分析')
st.caption('Stapply Open Job Market Data | Spark 统计结果可视化 | 招聘记录不等于实际招聘人数')
scope = '仅保留数据中标记为 active 的岗位' if report.get('scope') == 'active_only' else '全部招聘记录'
st.info(f'分析口径：{scope}。数据为历史快照，active 不代表当前仍在招聘。')
st.sidebar.header('筛选条件')
selected = st.sidebar.selectbox('岗位类别（地域、技能与门槛页面）', roles['job_category'].tolist(),
                                format_func=lambda x: role_names.get(x, x))
top_n = st.sidebar.slider('排名展示数量', 5, 20, 10)
st.sidebar.caption('更改筛选条件只影响相关图表；总体指标和职业阶段对比保持全样本口径。')
cols = st.columns(4)
cols[0].metric('招聘记录', f'{total:,}')
cols[1].metric('岗位类别', report['categories'])
cols[2].metric('必需技术技能关联', f"{int(report['required_technical_skill_records']):,}")
cols[3].metric('实习及初级岗位', f"{int(report['intern_entry_jobs']):,}")

tabs = st.tabs(['岗位总览', '地域分布', '技能需求', '学历与经验', '初入职场', '美国薪资'])
with tabs[0]:
    r = roles.assign(岗位=translated(roles.job_category, role_names))
    horizontal(r, '岗位', 'jobs', '各类AI岗位招聘记录数量',
               {'jobs': '招聘记录数', 'job_share_pct': '占全部记录（%）'}, ['job_share_pct'])
    st.caption('统计口径为数据集中的招聘记录，不代表全球市场真实份额。')
    st.dataframe(r[['岗位', 'jobs', 'job_share_pct', 'required_skill_coverage_pct']].rename(columns={
        'jobs': '招聘记录数', 'job_share_pct': '样本占比（%）', 'required_skill_coverage_pct': '必需技术技能提取覆盖率（%）'}),
        use_container_width=True, hide_index=True)

with tabs[1]:
    c = data['country_stats'].copy()
    unknown = int(c.loc[c.country_name.eq('Unknown'), 'jobs'].sum())
    st.caption(f'国家未知记录：{unknown:,} 条（{unknown / total:.1%}）。下方总体排名不包含未知。')
    c = c[c.country_name.ne('Unknown')].nlargest(top_n, 'jobs').copy()
    c['国家'] = translated(c.country_name, country_names)
    horizontal(c, '国家', 'jobs', '全球样本：已知国家招聘数量排名', {'jobs': '招聘记录数'})
    c = data['role_country_stats'].query('job_category == @selected').copy()
    c['国家'] = translated(c.country_name, country_names)
    horizontal(c.nlargest(top_n, 'jobs'), '国家', 'jobs', f'{role_names.get(selected, selected)}：国家分布（含未知）',
               {'jobs': '招聘记录数', 'rate_pct': '占该岗位类别（%）'}, ['rate_pct'])

with tabs[2]:
    st.caption('只统计数据提供方识别为 required 的技术技能；每项技能按不同 job_id 去重计数。比例分母为对应组的全部招聘记录。')
    overall = data['skill_overall'].nlargest(top_n, 'jobs')
    horizontal(overall, 'skill', 'rate_pct', '总体必需技术技能排名',
               {'skill': '技能', 'rate_pct': '记录占比（%）', 'jobs': '招聘记录数'}, ['jobs'])
    skill = data['role_skill_stats'].query('job_category == @selected').nlargest(top_n, 'jobs')
    coverage = roles.loc[roles.job_category.eq(selected), 'required_skill_coverage_pct'].iloc[0]
    st.write(f'所选岗位：**{role_names.get(selected, selected)}**；必需技术技能提取覆盖率：**{coverage:.2f}%**。')
    horizontal(skill, 'skill', 'rate_pct', '所选岗位必需技术技能排名',
               {'skill': '技能', 'rate_pct': '记录占比（%）', 'jobs': '招聘记录数'}, ['jobs'])
    st.caption('未提取出某技能不等于企业不要求该技能；各技能比例之和可超过 100%。')

with tabs[3]:
    st.caption('未知保留在分母中，不将缺失学历或经验解释为没有要求。经验区间为最低经验要求。')
    col1, col2 = st.columns(2)
    for container, file, field, mapping, title in [
        (col1, 'education_stats', 'education_minimum', edu_names, '最低学历分布'),
        (col2, 'experience_stats', 'experience_group', {'Unknown': '未知'}, '最低工作经验分布（年）')]:
        with container:
            f = data[file].query('job_category == @selected').copy()
            f['类别'] = translated(f[field], mapping)
            horizontal(f, '类别', 'rate_pct', title,
                       {'rate_pct': '占该岗位记录（%）', 'jobs': '记录数'}, ['jobs'])
    st.caption(f'当前岗位类别：{role_names.get(selected, selected)}。')

with tabs[4]:
    stages = data['stage_stats'].copy()
    stages['职业阶段'] = translated(stages.career_stage, stage_names)
    horizontal(stages, '职业阶段', 'group_jobs', '职业阶段分布（包括未知）', {'group_jobs': '招聘记录数'})
    ss = data['stage_skill_stats'].copy()
    entry = ss[ss.career_stage.eq('Intern/Entry')].nlargest(top_n, 'jobs')
    horizontal(entry, 'skill', 'rate_pct', '实习及初级岗位：热门必需技术技能',
               {'skill': '技能', 'rate_pct': '记录占比（%）', 'jobs': '招聘记录数'}, ['jobs'])
    # Compare the same skills across both known stages. A missing pair in the
    # aggregated results means no identified required skill, not no real demand.
    comparison = (ss.pivot(index='skill', columns='career_stage', values='rate_pct')
                  .reindex(entry['skill']).reindex(columns=['Intern/Entry', 'Other stated level'])
                  .fillna(0).rename(columns=stage_names).reset_index())
    long = comparison.melt(id_vars='skill', var_name='职业阶段', value_name='比例')
    fig = px.bar(long, x='skill', y='比例', color='职业阶段', barmode='group',
                 title='同一技能在不同已知职业阶段的需求比例', labels={'skill': '技能', '比例': '记录占比（%）'})
    st.plotly_chart(fig, use_container_width=True)
    st.caption('按各职业阶段全部记录计算；未知级别不参与技能对比。0 表示没有识别到明确要求，不代表实际没有需求。实习及初级岗位不是应届生录用记录。')

with tabs[5]:
    salary = data['us_salary_stats'].copy()
    st.caption(f"只使用美国且通过薪资质量筛选的 {int(report['us_valid_salary_jobs']):,} 条记录。数值为招聘年薪区间中点的统计量，单位 USD；不代表实际收入。")
    show_small = st.checkbox('显示有效薪资样本少于20条的岗位', value=False)
    if not show_small:
        salary = salary[salary.low_sample.eq(0)].copy()
    salary['岗位'] = translated(salary.job_category, role_names)
    salary['上四分位差'] = salary.p75_usd - salary.median_usd
    salary['下四分位差'] = salary.median_usd - salary.p25_usd
    salary = salary.sort_values('median_usd')
    fig = px.bar(salary, x='median_usd', y='岗位', orientation='h',
                 error_x='上四分位差', error_x_minus='下四分位差',
                 hover_data=['salary_n', 'p25_usd', 'p75_usd', 'iqr_outliers'],
                 title='美国岗位招聘年薪中位数（误差线为第25至75百分位）',
                 labels={'median_usd': '年薪（美元）', 'salary_n': '有效样本数', 'p25_usd': '第25百分位',
                         'p75_usd': '第75百分位', 'iqr_outliers': '已标记离群值数'})
    fig.update_layout(height=max(420, len(salary) * 34 + 130))
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(salary[['岗位', 'salary_n', 'p25_usd', 'median_usd', 'p75_usd', 'iqr_outliers']].rename(columns={
        'salary_n': '样本数', 'p25_usd': '第25百分位', 'median_usd': '中位数', 'p75_usd': '第75百分位',
        'iqr_outliers': '离群值数'}), use_container_width=True, hide_index=True)
    st.caption('薪资披露率较低，样本可能存在选择偏差；四分位区间不是置信区间。已标记的离群值仍保留。')

st.divider()
st.caption('数据来源：Stapply Open Job Market Data（招聘元数据，CC0 1.0）；本平台仅展示聚合结果。技能与岗位分类依赖原始数据提取规则。')
