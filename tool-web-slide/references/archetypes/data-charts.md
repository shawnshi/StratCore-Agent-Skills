# 量化图表、增长桥与微图表记分卡蓝图库 (Quantitative & Consulting Chart Archetypes v3.1)

本文件涵盖实证统计与管理咨询定量原型（`bar-cagr`、`clinical-forest`、`biostat-split`、`waterfall-bridge`、`sankey-funnel`、`emr-radar`、`table1-scorecard`）。**统一通过 `<script type="application/json" data-svg-chart>` 调用 `scripts/svg_charts.py` 参数化编译。**

## 1. 原型 W：咨询级增长桥条形图 + 顶部椭圆 CAGR 跨柱弧 (`bar_cagr_bridge`)

支持 `"orientation": "vertical" | "horizontal"`，自动计算柱高并在首尾柱顶跨接麦肯锡标志性椭圆复合增长率/净增幅呼叫弧：

```html
<div class="stage-open flex-1">
  <div class="svg-stage">
    <script type="application/json" data-svg-chart>
    {
      "type": "bar_cagr_bridge",
      "unit": "家",
      "cagr_badge": "CAGR +68% · 规模化提速",
      "bars": [
        {"label": "2023 试点验证", "value": 18, "role": "muted"},
        {"label": "2024 标杆突破", "value": 52, "role": "indigo"},
        {"label": "2025 区域连片", "value": 96, "role": "secondary"},
        {"label": "2026 核心深水区", "value": 150, "role": "accent"}
      ]
    }
    </script>
  </div>
</div>
```

## 2. 原型 M / B：森林图 (`forest_plot`) 与防碰撞阶梯曲线 (`kaplan_meier_step`)

- **森林图（`forest_plot`）**：内置 `<defs><marker>` 双向获益引导箭头、各亚组置信区间横杠与合并效应菱形标。
- **阶梯累积曲线（`kaplan_meier_step`）**：强制使用 `M/H/V` 直角阶梯折线，并内置 **1D 末端标签排斥算法（`dodge_y_positions`）**，即使两条曲线终点接近也绝不发生文字重叠。

## 3. 原型 K / N：负值防穿模瀑布图 (`waterfall_bridge`) 与流量守恒桑基图 (`sankey_flow`)

- **归因瀑布图（`waterfall_bridge`）**：自动识别成本压降负值柱与跨越零轴区间，将分类轴锚定于最低谷底之下，杜绝负柱压穿 X 轴文字。
- **流量守恒桑基图（`sankey_flow`）**：按 `value`/`ratio` 自动计算每个节点进出口的**纵向端口堆叠偏移（Port Stacking）**，多分支丝带并列分流，仅对最大价值主航道启用单根低频流光引导。

## 4. 原型 S：内嵌微数据条与哈维球的出版级三线表 (`table1-scorecard`)

在 `.c-table-editorial` 单元格内原生组合 `.c-sparkbar` 与 `.c-harvey`（遵循 MWG 无障碍规范，表头 `<th scope="col">` 必须显式标注列作用域）：

```html
<table class="c-table-editorial tabular-nums">
  <thead>
    <tr>
      <th scope="col">核心考核维度</th>
      <th scope="col">基线组</th>
      <th scope="col">智能协同组</th>
      <th scope="col">效能跃迁幅度</th>
      <th scope="col">闭环成熟度</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="font-semibold t-primary">病历书写与文书耗时</td>
      <td>基线 100%</td>
      <td class="t-accent font-bold">-60% 压缩</td>
      <td>
        <div class="c-sparkbar"><span class="spark-track"><span class="spark-fill" style="--pct: 60%;"></span></span><span class="t-accent font-bold">60%</span></div>
      </td>
      <td><span class="c-harvey" data-fill="100" role="img" aria-label="成熟度 100%"></span> <span class="text-xs t-secondary ml-1">全院投产</span></td>
    </tr>
  </tbody>
</table>
```

## 5. 原型 AD（v3.6 新增）：迭代剩余工作量燃尽图 (`burndown_chart`)

自动计算理想基线、理想与实际偏差阴影区及预测趋势线（导出 `.pptx` 时自动映射为原生可编辑折线图）：

```html
<div class="stage-open flex-1">
  <div class="svg-stage">
    <script type="application/json" data-svg-chart>
    {
      "type": "burndown_chart",
      "labels": ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"],
      "actual": [120, 108, 92, 74, 54, null, null, null],
      "forecast": [null, null, null, null, 54, 34, 15, 0],
      "y_label": "待验收需求点数 (pts)",
      "x_label": "Sprint 冲刺周期"
    }
    </script>
  </div>
</div>
```

## 6. 原型 AE / AF / AG（v4.1 新增）：独立比例尺微条表 (`bar_table`)、前后差距哑铃图 (`dumbbell_gap`) 与龙卷风敏感性模型 (`estimate_model`)

- **多指标独立比例尺微条表（`bar_table`）**：每列独立归一化，首行支持 `"benchmark": true` 灰色中位数/行业基线（不拉偏比例尺），目标行设 `"highlight": true`，末列支持 `{"status": "pass"|"watch"|"fail", "text": "..."}` 状态芯片。
- **前后跃迁哑铃图（`dumbbell_gap`）**：共享单轴双点连线 + 右侧净变化衍生列，默认按差距幅度自动排序（`sort_by_gap: true`）。
- **驱动因子与龙卷风敏感性模型（`estimate_model`）**：左表列明假设的基准值与低~高区间，右图基于 `calc` 实时重算单因子波动范围并按振幅从大到小排列双向龙卷风条形。
- **局部编号锚点联动（`marks` + `outline`）**：`bar_cagr_bridge`、`waterfall_bridge`、`stacked_bar_100` 与 `grouped_bar` 支持 `marks: [{"label": "2026 核心深水区", "n": 1, "note": "主增量"}]` 及 `outline: {"labels": ["2023 试点验证", "2024 标杆突破"], "n": 2, "caption": "验证期"}`，与侧边栏带 `.c-mark-badge`（或 DeckIR `text.numbered: true`）的条目自动 `1:1` 编号对账。

## 7. 原型 AI / AJ / AK / AL（v4.2 新增）：100% 结构堆叠图 (`stacked_bar_100`)、多序列情景折线 (`multi_line`)、分组对比柱图 (`grouped_bar`) 与不等宽边际成本曲线 (`cost_curve`)

- **100% 结构份额堆叠图（`stacked_bar_100`）**：`{"type": "stacked_bar_100", "categories": ["2024", "2025", "2026E"], "series": [{"name": "结构化病历", "values": [25, 48, 72], "role": "accent"}, {"name": "传统手工", "values": [75, 52, 28], "role": "muted"}]}`，自动归一化至 `100%` 并绘制跨期份额迁移虚线（导出 PPTX 映射为原生 `percentStacked` 图表）。
- **多序列趋势与情景折线图（`multi_line`）**：支持 `2–6` 条情景或同业对标曲线、可选 `forecast_from` 预测区间分隔线与 `target_band` 目标区间带，曲线末端自动执行垂直防碰撞直接标名（导出 PPTX 映射为原生多序列 `<c:lineChart>`）。
- **多维分组对比柱图（`grouped_bar`）**：支持跨零轴正负并列柱、可选 `benchmark_value` 标杆横线及 `marks`/`outline` 编号圈注（导出 PPTX 映射为原生 `clustered` 柱状图）。
- **不等宽边际成本与降本价值曲线（`cost_curve`）**：`{"type": "cost_curve", "x_unit": "万例", "y_unit": "元/例", "levers": [{"label": "语音查房", "width": 45, "cost": -110}, {"label": "专科硬件", "width": 20, "cost": 35}]}`，横轴宽度代表可覆盖业务规模、纵轴正负高度代表单位净成本/净节约，默认按边际成本升序排列（导出 PPTX 自动投影为原生可编辑矢量形状）。
