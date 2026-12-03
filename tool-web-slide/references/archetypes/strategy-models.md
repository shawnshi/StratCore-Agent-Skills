# 战略模型、利润池矩阵与商业路线图蓝图库 (Strategy, Mekko & Horizon Archetypes v2.6)

本文件提供战略咨询、价值池拆解与演进规划原型（`mekko-matrix`、`horizon-roadmap`、`maturity-staircase`、`quadrant-sweetspot`、`pathway` 波特价值链、`policy-grid` 指标钩稽树、`role-pitch` 分角色话术沙盘）的 v2.6 标准骨架。

## 1. 原型 V（v2.6 新增）：Marimekko 市场规模与价值池不等宽矩阵 (`marimekko_matrix`)

横轴按细分板块权重不等宽切分（总和 100%），纵轴按价值结构堆叠，一眼看清战略利润池/痛点池重心：

```html
<div class="stage-open flex-1">
  <div class="svg-stage">
    <script type="application/json" data-svg-chart>
    {
      "type": "marimekko_matrix",
      "x_label": "全院临床与运营工作负荷占比 (%)",
      "y_label": "智能体可替代与人机协同结构 (%)",
      "columns": [
        {"name": "住院病历与护理文书", "share": 38, "segments": [
          {"label": "AI 伴随自动生成 (65%)", "value": 65, "role": "sweet"},
          {"label": "医生核准签章 (35%)", "value": 35, "role": "muted"}
        ]},
        {"name": "多源查房与专科质控", "share": 34, "segments": [
          {"label": "意图驱动秒级重组 (72%)", "value": 72, "role": "secondary"},
          {"label": "疑难多学科研判 (28%)", "value": 28, "role": "muted"}
        ]},
        {"name": "DRG/DIP 事中风控", "share": 28, "segments": [
          {"label": "实时规则拦截 (80%)", "value": 80, "role": "indigo"},
          {"label": "人工申诉复核 (20%)", "value": 20, "role": "muted"}
        ]}
      ]
    }
    </script>
  </div>
</div>
```

## 2. 原型 T / L（v2.6 新增）：三波次演进路线图 (`horizon_roadmap`) 与四阶物理阶梯 (`.c-staircase-grid`)

- **三波次 S 曲线路线图（`horizon_roadmap`）**：渲染 H1 筑底、H2 扩张、H3 自智三阶段卡片、平滑 S 型价值跃升曲线与里程碑锚点：
```html
<div class="stage-open flex-1">
  <div class="svg-stage">
    <script type="application/json" data-svg-chart>
    {
      "type": "horizon_roadmap",
      "horizons": [
        {"phase": "HORIZON 01 · 底座共生", "title": "存量不拆 · 高频单点破局", "desc": "WiNTalk 语音病历与端侧算力快速上线", "kpi": "书写压缩 -60%"},
        {"phase": "HORIZON 02 · 专科贯通", "title": "三流合一 · 事中质控闭环", "desc": "重症预警、影像内涵质控与医保防线全链路合龙", "kpi": "预警提前 3h"},
        {"phase": "HORIZON 03 · 原生自智", "title": "IHS 演进 · 主动协同医院", "desc": "MCP 总线驱动全院多智能体蜂群自治协同", "kpi": "1天级敏捷构建"}
      ]
    }
    </script>
  </div>
</div>
```
- **四阶物理递升阶梯（`.c-staircase-grid`）**：容器内放置 4 个 `.stair-step` 子块，CSS 自动赋予 `62% → 75% → 88% → 100%` 递升物理高度与语义顶边。

## 3. 波特价值链 (`value_chain_porter`)、正交钩稽树 (`causal_kpi_tree`) 与无损分页话术靶场 (`role-pitch`)

- **`value_chain_porter`**：v2.6 采用 `<defs><marker>` 矢量箭头与正交圆角 RWD 闭环回流轨，彻底淘汰字符箭头。
- **`causal_kpi_tree`**：采用正交圆角汇流折线（`ortho_elbow_path`）建立“考核指标 → 运营抓手 → 数智底座”因果传导链。
- **`role-pitch`**：`data-tabs data-print-expand="all"` 在交互汇报时点击切换角色，在导出 PDF 时由 `slide-engine.js` 自动克隆为多张独立 `1920×1080` 分页幻灯片，零高度裁切。
