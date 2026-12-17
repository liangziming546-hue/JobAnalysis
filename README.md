# 基于 Spark 的人工智能行业招聘需求与技能分析及可视化

《云计算与大数据》课程项目：使用 Pandas 完成招聘数据清洗与特征提取，采用本地 PySpark 完成多维聚合统计，以 Streamlit 和 Plotly 展示分析结果。实验采用本地计算、阿里云 ECS 展示的架构，无需 Hadoop、HDFS 或多节点 Spark 集群。

## 项目目录

```text
JobAnalysis/
├── README.md
├── .gitignore
├── clean.py                     # 数据清洗与特征提取
├── analyze.py                   # PySpark 分组统计
├── test_spark.py                 # Spark 环境测试
├── requirements-analysis.txt    # 清洗与计算依赖
├── data/
│   └── README.md                # 原始数据下载及放置说明
└── dashboard/
    ├── app.py                   # Streamlit 可视化入口
    ├── requirements.txt         # 展示端依赖
    ├── README.txt
    └── results/                 # 已保存的 11 份聚合统计 CSV
```

## 1. 快速体验（不需要重新计算）

环境：Python 3.10 及以上；实验使用 Pandas 2.3.3 和 PySpark 3.5.3。

在项目根目录打开 PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r dashboard/requirements.txt
python -m streamlit run dashboard/app.py
```

浏览器访问 http://localhost:8501 。网页可展示岗位总览、地域分布、技能需求、学历与经验、初入职场和美国薪资六个模块。

## 2. 从原始数据完整复现

先安装 Java 17 并确保 `java -version` 可运行，必要时设置 JAVA_HOME。按照 [原始数据说明](data/README.md) 下载和放置三个文件。在项目根目录运行：

```powershell
python -m pip install -r requirements-analysis.txt
python test_spark.py
python clean.py --input-dir data --output-dir data/cleaned
python analyze.py --input-dir data/cleaned --output-dir dashboard/results --active-only --master "local[2]"
python -m streamlit run dashboard/app.py
```

其中 --active-only 表示仅统计数据快照中标记 active 的记录，并不保证这些岗位当前仍在招聘。如果使用其他版本的数据，统计数字可能与下文不同。

## 3. 实验结果

| 指标 | 数值 |
|---|---:|
| active 招聘记录 | 33,784 |
| 岗位类别 | 17 |
| 必需技术技能关联 | 129,231 |
| 至少识别一项必需技术技能的岗位 | 15,836 |
| 实习及初级岗位 | 1,844 |
| 美国有效薪资样本 | 1,927 |

结果文件包含岗位类别、地域、岗位与地域、总体技能、岗位技能、学历、经验、职业阶段、阶段技能、美国薪资，以及分析摘要。统计比例仅描述数据快照内的样本。

## 4. 阿里云 ECS 部署示例

将 dashboard 文件夹上传至 Linux ECS 后，在 dashboard 目录运行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

仅为课程演示临时放行 ECS 安全组的 TCP 8501 端口，尽量限制来源 IP。访问 `http://<ECS公网IP>:8501`。演示结束后按实际需要关闭公网访问，避免在仓库中保存服务器凭据或密钥。

## 5. 数据来源与限制

- Kaggle：Irfan Ahmad, *Global AI Job Market: Real Jobs & Skills*（CC0: Public Domain）。
- Apache Spark、Pandas、Streamlit、Plotly。
- 地区分布不均，部分学历、经验和技能字段缺失；仅用于样本内分析和课程学习，不代表全球市场完整情况。
