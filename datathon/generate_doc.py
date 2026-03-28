"""
生成 call_center.docx —— 客服电话预测项目原理说明文档。

用法:
    python generate_doc.py                     # 在当前目录生成
    python generate_doc.py --out D:/datathon/call_center.docx
"""

import argparse
import pathlib
from docx import Document
from docx.shared import Pt, RGBColor, Inches, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import math


# ─────────────────────────── helpers ────────────────────────────

def heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.color.rgb = RGBColor(0x1F, 0x49, 0x7D)
    return p


def body(doc, text):
    p = doc.add_paragraph(text)
    p.paragraph_format.space_after = Pt(6)
    return p


def formula(doc, text):
    """灰底等宽字体显示公式."""
    p = doc.add_paragraph()
    p.paragraph_format.left_indent  = Cm(1)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after  = Pt(3)
    run = p.add_run(text)
    run.font.name = "Courier New"
    run.font.size = Pt(10)
    # light grey shading
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  "F2F2F2")
    pPr.append(shd)
    return p


def bullet(doc, text, level=0):
    p = doc.add_paragraph(text, style="List Bullet")
    p.paragraph_format.left_indent = Cm(1 + level * 0.5)
    return p


def table_2col(doc, rows, header=("参数", "说明")):
    tbl = doc.add_table(rows=len(rows)+1, cols=2)
    tbl.style = "Table Grid"
    # header
    for i, h in enumerate(header):
        cell = tbl.cell(0, i)
        cell.text = h
        for run in cell.paragraphs[0].runs:
            run.bold = True
        cell._tc.get_or_add_tcPr()
    for r, (a, b) in enumerate(rows, start=1):
        tbl.cell(r, 0).text = a
        tbl.cell(r, 1).text = b
    doc.add_paragraph()


# ─────────────────────────── main ───────────────────────────────

def build(out_path: str):
    doc = Document()

    # ── 页面设置 ──
    section = doc.sections[0]
    section.page_width  = Inches(8.27)
    section.page_height = Inches(11.69)
    section.left_margin = section.right_margin = Cm(2.5)

    # ══════════════════════════════════════════
    # 封面
    # ══════════════════════════════════════════
    doc.add_paragraph()
    title = doc.add_heading("客服来电量预测与人员配置系统", 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph("原理说明文档")
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.runs[0].font.size = Pt(14)
    doc.add_paragraph()
    doc.add_page_break()

    # ══════════════════════════════════════════
    # 第一章 问题定义
    # ══════════════════════════════════════════
    heading(doc, "第一章  问题定义", 1)
    body(doc,
         "本项目基于两年历史客服电话数据及当年 1—7 月数据，以 30 分钟为最小时间粒度，"
         "预测 8 月份每个时间段的：")
    bullet(doc, "来电量（calls per 30-min slot）")
    bullet(doc, "平均通话时长（秒/分钟）")
    body(doc, "并据此完成：")
    bullet(doc, "最优人员配置建议")
    bullet(doc, "挂断率（abandon rate）估算")
    body(doc,
         "评分规则：预测误差越小得分越高；人员过剩的惩罚权重 > 人员不足，"
         "因此模型在设计上应偏向「精简」而非「保守」。")

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 第二章 数据预处理
    # ══════════════════════════════════════════
    heading(doc, "第二章  数据预处理", 1)

    heading(doc, "2.1  数据加载与对齐", 2)
    body(doc,
         "原始数据以 CSV 格式存储，字段包括 datetime、call_volume、avg_duration_s、"
         "abandoned_calls。加载后执行：")
    bullet(doc, "去重：删除重复的 datetime 行")
    bullet(doc, "时间网格补全：以 30 分钟为步长，将不连续时间戳补全为完整序列")
    bullet(doc, "缺失值填充：call_volume 填 0，avg_duration_s 线性插值")

    heading(doc, "2.2  训练集 / 预测集划分", 2)
    body(doc,
         "以 8 月 1 日 00:00 为截止点，之前所有数据作为训练集；"
         "8 月所有 30 分钟时间槽（共 31 × 48 = 1,488 条）构成预测骨架（无标签）。")

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 第三章 特征工程
    # ══════════════════════════════════════════
    heading(doc, "第三章  特征工程", 1)

    heading(doc, "3.1  日历特征", 2)
    body(doc, "从时间戳直接提取：小时、分钟、一天中的槽位（0–47）、星期几、日期、月份、年份、是否周末、是否节假日。")

    heading(doc, "3.2  周期性编码（Cyclic Encoding）", 2)
    body(doc,
         "小时、星期、月份本质上是「循环」的（23 时与 0 时相邻，周日与周一相邻）。"
         "若直接使用整数编码，模型无法感知首尾的连续性。"
         "因此用正余弦函数将其映射到单位圆：")
    formula(doc, "sin_x = sin(2π · x / T)")
    formula(doc, "cos_x = cos(2π · x / T)")
    body(doc, "其中 T 为周期长度（slot_of_day: T=48，day_of_week: T=7，month: T=12）。"
              "每个周期特征生成两列，模型能正确理解周期边界。")

    heading(doc, "3.3  滞后特征（Lag Features）", 2)
    body(doc,
         "时间序列中，过去同一时段的值对未来有强预测力。"
         "以「30 分钟槽」为单位设置以下滞后：")
    table_2col(doc, [
        ("lag 48",   "昨天同一时刻"),
        ("lag 96",   "前天同一时刻"),
        ("lag 336",  "上周同一时刻（7 × 48）"),
        ("lag 672",  "两周前同一时刻"),
        ("lag 2016", "六周前同一时刻"),
        ("lag 4368", "约三个月前同一时刻（91天）"),
    ])

    heading(doc, "3.4  滚动统计特征", 2)
    body(doc,
         "以上周同一时刻为起点，向前看 4 周内相同时间槽的均值与标准差：")
    formula(doc, "roll_mean = mean( lag336, lag336+48, ..., lag336+4×336 )")
    formula(doc, "roll_std  = std ( 同上 )")
    body(doc, "均值反映「基线水平」，标准差反映「波动幅度」，帮助模型识别高变异时段。")

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 第四章 预测模型
    # ══════════════════════════════════════════
    heading(doc, "第四章  预测模型（LightGBM 分位数回归）", 1)

    heading(doc, "4.1  为何选择 LightGBM", 2)
    body(doc,
         "LightGBM 是基于梯度提升决策树（GBDT）的高效实现，具备：")
    bullet(doc, "处理大规模表格数据速度快")
    bullet(doc, "天然支持缺失值（lag 特征的头部会产生 NaN）")
    bullet(doc, "内置分位数损失函数，可输出任意分位数预测")
    bullet(doc, "特征重要性可解释")

    heading(doc, "4.2  分位数回归原理", 2)
    body(doc,
         "普通回归最小化均方误差（MSE），等价于预测条件均值 E[Y|X]。"
         "分位数回归最小化「检验函数（Pinball Loss）」，预测条件分位数 Q_τ[Y|X]：")
    formula(doc, "L_τ(y, ŷ) = τ · max(y - ŷ, 0)  +  (1-τ) · max(ŷ - y, 0)")
    body(doc,
         "当 τ=0.5 时等价于 MAE（预测中位数）；"
         "当 τ=0.4 时，模型倾向于给出略低于中位数的预测，"
         "使推荐人数偏少 ——  与「过剩惩罚更大」的评分规则吻合。")
    body(doc,
         "本项目默认 τ=0.40，可通过 --quantile_alpha 参数调整。")

    heading(doc, "4.3  时间序列交叉验证", 2)
    body(doc,
         "普通 K-Fold 会造成数据泄露（用未来数据预测过去）。"
         "时间序列交叉验证（TimeSeriesSplit）保证验证集始终在训练集之后：")
    bullet(doc, "Fold 1：训练 [0, T1)，验证 [T1, T2)")
    bullet(doc, "Fold 2：训练 [0, T2)，验证 [T2, T3)")
    bullet(doc, "Fold 3：训练 [0, T3)，验证 [T3, T4)")
    body(doc,
         "每折记录最佳迭代轮数（early stopping），取三折平均值作为最终模型的 n_estimators，"
         "再用全量训练数据重新拟合一个最终模型。")

    heading(doc, "4.4  两个独立模型", 2)
    body(doc,
         "来电量（整数，泊松分布特征）与通话时长（连续，近似正态）分布差异大，"
         "因此分别训练两个独立的 LightGBM 模型，不共享参数。")

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 第五章 人员配置 —— Erlang-C 模型
    # ══════════════════════════════════════════
    heading(doc, "第五章  人员配置——Erlang-C 排队模型", 1)

    heading(doc, "5.1  M/M/N 排队论基础", 2)
    body(doc,
         "客服中心可建模为 M/M/N 排队系统：")
    bullet(doc, "M（Markov）：来电到达服从泊松过程，到达率 λ（次/分钟）")
    bullet(doc, "M：通话时长服从指数分布，服务率 μ = 1 / 平均时长（次/分钟/坐席）")
    bullet(doc, "N：并行坐席数量")
    body(doc, "系统的交通强度（Erlang 值）为：")
    formula(doc, "A = λ / μ  =  来电率 × 平均时长")
    body(doc, "要使系统稳定（队列不无限增长），必须满足 N > A。")

    heading(doc, "5.2  Erlang-C 公式", 2)
    body(doc,
         "Erlang-C 给出「来电需要等待」的概率 C(N, A)：")
    formula(doc,
        "C(N, A) =  [ A^N / (N! · (1 - A/N)) ]  /  [ Σ_{k=0}^{N-1} A^k/k!  +  A^N/(N!·(1-A/N)) ]")
    body(doc,
         "C(N, A) 越大，来电者越可能等待。"
         "给定目标服务水平 SL（如 70% 来电无需等待），"
         "求满足 C(N, A) ≤ 1 - SL 的最小整数 N，即为所需坐席数。")

    heading(doc, "5.3  非对称惩罚调整", 2)
    body(doc,
         "评分规则：过多坐席的惩罚权重 β > 人员不足的惩罚权重 α。"
         "最优服务水平目标应向「低」偏移：")
    formula(doc, "effective_SL = base_SL × α / (α + β)")
    body(doc,
         "例如 base_SL=0.70，α=1，β=2：effective_SL = 0.70 × 1/3 ≈ 0.23。"
         "用此更低的 SL 代入 Erlang-C，得到更精简的坐席数，"
         "从而减少因过度配置带来的惩罚。")

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 第六章 挂断率估计 —— Erlang-A 模型
    # ══════════════════════════════════════════
    heading(doc, "第六章  挂断率估计——Erlang-A 近似", 1)

    heading(doc, "6.1  模型扩展", 2)
    body(doc,
         "Erlang-C 假设来电者无限耐心。实际中，等待超过忍耐阈值后来电者会挂断。"
         "Erlang-A（M/M/N+M）在 Erlang-C 基础上增加一个「放弃率」参数：")
    formula(doc, "μ_patience = 1 / 平均忍耐时间（分钟）")

    heading(doc, "6.2  挂断率公式", 2)
    body(doc, "挂断（放弃）概率近似为：")
    formula(doc, "P(abandon) ≈  C(N,A) · μ_patience  /  ( μ_patience + N·μ - λ )")
    body(doc,
         "分子：有来电在等待 × 单位时间放弃率。"
         "分母：系统「消化能力」= 放弃 + 服务完成 - 新到来电。")
    body(doc,
         "当系统过载（N·μ < λ）时，分母趋近于 0，挂断率趋近 1；"
         "系统宽松时 C(N,A)→0，挂断率趋近 0。")
    body(doc, "默认忍耐时间设为 2 分钟（120 秒），可通过参数调整。")

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 第七章 评价指标
    # ══════════════════════════════════════════
    heading(doc, "第七章  评价指标", 1)

    heading(doc, "7.1  预测误差", 2)
    table_2col(doc, [
        ("RMSE",  "均方根误差，对大误差敏感"),
        ("MAPE",  "平均绝对百分比误差，相对指标（%）"),
    ], header=("指标", "说明"))

    heading(doc, "7.2  人员配置非对称损失", 2)
    body(doc, "非对称 MAE（Asymmetric MAE）定义为：")
    formula(doc,
        "Loss = β · mean( max(N_pred - N_true, 0) )   ← 过剩惩罚\n"
        "     + α · mean( max(N_true - N_pred, 0) )   ← 不足惩罚")
    body(doc, "竞赛中 β > α，本项目默认 β=2，α=1。")

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 第八章 端到端流程总结
    # ══════════════════════════════════════════
    heading(doc, "第八章  端到端流程总结", 1)
    table_2col(doc, [
        ("Step 1  数据加载",      "load() → 补全 30 分钟网格，填充缺失值"),
        ("Step 2  特征工程",      "日历特征 + 周期编码 + 滞后特征 + 滚动统计"),
        ("Step 3  模型训练",      "LightGBM Pinball Loss (τ=0.40)，时序 CV 选轮次"),
        ("Step 4  预测",          "预测 8 月 1488 个时间槽的来电量 & 时长"),
        ("Step 5  人员配置",      "Erlang-C 求最小坐席数，非对称 SL 调整"),
        ("Step 6  挂断率",        "Erlang-A 近似计算每槽挂断概率与绝对数量"),
        ("Step 7  输出",          "submission.csv：6 列预测结果"),
    ], header=("步骤", "内容"))

    doc.add_paragraph()

    # ══════════════════════════════════════════
    # 附录
    # ══════════════════════════════════════════
    heading(doc, "附录  关键参数说明", 1)
    table_2col(doc, [
        ("quantile_alpha",  "0.40  | 分位数回归的 τ，越小预测越低，人数越少"),
        ("service_level",   "0.70  | Erlang-C 基准服务水平"),
        ("over_penalty",    "2.0   | 过剩惩罚权重 β"),
        ("under_penalty",   "1.0   | 不足惩罚权重 α"),
        ("patience_min",    "2.0   | 来电者平均忍耐等待时间（分钟）"),
        ("n_splits",        "3     | 时序交叉验证折数"),
    ])

    # ── 保存 ──
    out = pathlib.Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    print(f"文档已保存 → {out}")


# ─────────────────────────── entry ──────────────────────────────

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="call_center.docx",
                    help="输出路径，例如 D:/datathon/call_center.docx")
    args = ap.parse_args()
    build(args.out)
