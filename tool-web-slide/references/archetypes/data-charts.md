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
