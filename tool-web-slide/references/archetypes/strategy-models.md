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

## 2. 原型 T / L（v3.6 升级）：三波次演进路线图 (`horizon_roadmap`) 与四阶物理阶梯 (`.c-staircase-grid`)

- **三波次 S 曲线路线图（`horizon_roadmap`）**：渲染 H1 筑底、H2 扩张、H3 自智三阶段卡片（自动 2 行折行防溢出）、平滑 S 型价值跃升曲线、里程碑锚点及可选 `date` / `timeframe` 底轴刻度：
```html
<div class="stage-open flex-1">
  <div class="svg-stage">
    <script type="application/json" data-svg-chart>
    {
      "type": "horizon_roadmap",
      "horizons": [
        {"phase": "HORIZON 01 · 底座共生", "title": "存量不拆 · 高频单点破局", "desc": "语音病历与端侧算力快速上线", "kpi": "书写压缩 -60%", "date": "2026 Q1-Q2"},
        {"phase": "HORIZON 02 · 专科贯通", "title": "三流合一 · 事中质控闭环", "desc": "重症预警、影像内涵质控与医保防线全链路合龙", "kpi": "预警提前 3h", "date": "2026 Q3-Q4"},
        {"phase": "HORIZON 03 · 原生自智", "title": "IHS 演进 · 主动协同医院", "desc": "MCP 总线驱动全院多智能体蜂群自治协同", "kpi": "1天级敏捷构建", "date": "2027+"}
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

## 4. 原型 Y / Z / AC（v3.6 新增）：战略金字塔 (`pyramid_hierarchy`)、思维导图 (`mind_map_radial`) 与项目甘特图 (`gantt_schedule`)

- **战略金字塔（`pyramid_hierarchy`）**：自动识别窄塔尖防截断，并由右侧开放式说明行承载机理拆解：
```json
{
  "type": "pyramid_hierarchy",
  "callout_header": "医院数智化四层治理架构",
  "tiers": [
    {"label": "临床自智决策", "metric": "Top 5%", "desc": "多智能体协同制定个体化诊疗路径", "role": "accent"},
    {"label": "事中规则护栏", "metric": "L3", "desc": "DRG/DIP 与用药禁忌实时拦截", "role": "indigo"},
    {"label": "医疗语义层 MSL", "metric": "L2", "desc": "跨系统术语对齐与循证证据链", "role": "secondary"},
    {"label": "可信数据与算力底座", "metric": "L1", "desc": "院内异构算力池与主索引标准化", "role": "muted"}
  ]
}
```

- **多级思维导图（`mind_map_radial`）**：支持 `balanced`（左右双翼平衡）或 `right`（单侧展开）模式及有机三次贝塞尔分支：
```json
{
  "type": "mind_map_radial",
  "root": "智能体医院底座",
  "root_sub": "1+X 解耦演进",
  "layout": "balanced",
  "branches": [
    {"title": "临床协同场景", "role": "accent", "children": ["床旁语音查房", "病历内涵质控", "MDT 会诊摘要"]},
    {"title": "运营与医保风控", "role": "secondary", "children": ["DRG 费用预警", "床位资源调度"]},
    {"title": "语义与知识中枢", "role": "indigo", "children": ["临床术语本体", "循证知识图谱", "患者主索引"]},
    {"title": "安全与工程治理", "role": "muted", "children": ["医生终审签章", "审计全链路溯源"]}
  ]
}
```

- **项目甘特图（`gantt_schedule`）**：支持时间刻度网格、任务进度填充、里程碑菱形标、`today_pos` 当前节点竖线与前置依赖折线：
```json
{
  "type": "gantt_schedule",
  "time_labels": ["M1", "M2", "M3", "M4", "M5", "M6"],
  "today_pos": 2.5,
  "tasks": [
    {"id": "t1", "label": "核心主索引与接口摸底", "start": 0, "end": 2, "progress": 100, "role": "secondary"},
    {"id": "t2", "label": "医疗语义层部署与联调", "start": 1.5, "end": 4, "progress": 65, "role": "accent"},
    {"id": "t3", "label": "专科试点验收里程碑", "start": 4, "end": 4, "milestone": true, "tag": "试运行冻结"},
    {"id": "t4", "label": "全院临床科室推广上线", "start": 4, "end": 6, "progress": 0, "role": "indigo"}
  ],
  "dependencies": [
    {"from": "t1", "to": "t2"},
    {"from": "t2", "to": "t3"},
    {"from": "t3", "to": "t4"}
  ]
}
```
