---
name: tool-web-slide
description: 构建符合MWG 1.0规范、支持暗亮双场色板、SVG架构图、提词器与16:9 PDF导出的出版级单文件交互式网页PPT（Standalone HTML Deck），含多视角交叉审计精修。
---
# Web Slide Builder (v3.1 Six-Pillar Keynote × Consulting × MWG 1.0 Flagship Edition)

将大纲、调研纪要、讲稿或结构化方案构建为**融合“戏剧化叙事弧线、3秒极简高对比画布、破屏数字视觉锤、端到端 `[data-live-demo]` 实战回放、Apple 标志性拍照级 `bento-summary` 总览墙与 5–8 分钟波浪式舞台控场”六大发布会核心要素**，兼具麦肯锡/埃森哲/普华永道因果严谨性、**GoogleChrome/modern-web-guidance (MWG 1.0)** 原生 Web 平台与无障碍合规标准，并支持无损分页 PDF 导出的单文件交互式网页 PPT（Standalone HTML Deck）。

## 何时触发与场景边界

- 当用户要求制作网页 PPT、交互式幻灯片、HTML 演示文稿、Apple/Microsoft/Tesla 级产品与技术发布会 Keynote、战略咨询汇报、售前赋能课件或学术报告幻灯片时触发。
- 默认保持通用品牌中立（`swiss` 纯正碳黑/克莱因蓝画廊白，或 `magazine` 暖纸社论风）；仅当任务明确指定卫宁健康 / WiNEX / WiNGPT 或要求临床专属品牌体系时，才读取 `built-in-skills/style-winning-clinical.md` 启用 `winning-clinical` 主题。

## 1. Apple × Microsoft × Tesla 发布会六大核心机制

1. **要素一：四幕戏剧化叙事弧线与转折短标题特权**
   - 打破“目录—背景—功能—总结”平铺直叙，按 **`现状痛点立靶 (pain) → 现有方案的伪解法妥协 (compromise) → 新范式破局揭示 (pivot/reveal) → 改变后的新图景 (vision)`** 层层推进。
   - **双轨标题制**：常规分析页（`data-page-role="content"`）使用 `20–36` 字麦肯锡因果判断标题；而在戏剧转折页、3秒宣言页与压轴揭幕页（声明 `data-page-role="pivot" | "reveal" | "breather"` 或 `data-layout="billboard" | "reveal" | "focus"`），开放 **6–18 字悬念/揭幕短标题特权**（审计器自动豁免长动词限制）。

2. **要素二：极简高对比画布与分角色双轨密度门禁（3 秒锁焦点）**
   - **黑曜石镜面暗场（`#060A12`）× 抗投影冷铂金亮场（`#F1F5F9`）**，通过根级 `color-scheme` 与 CSS `light-dark()` 原生切换，全舞台最小字号硬底线 `17px`（零 `#hex`/`rgb()` 硬编码色值，单页非红线色彩熵 `<4` 族）。
   - **分角色预算**：极简宣言页（`billboard` / `focus`）严控 `<=240` 字与 `<=4` 框；常规内容页（`content`）严控 `<=380` 字与 `<=8` 框且图表优先挂载于无外框 `.stage-open`；章节总览页（`bento-summary`）专属放宽至 `<=14` 拼图格与 `<=460` 字。

3. **要素三：具象化破屏数字视觉锤与 `1x vs Nx` 倍率碾压条**
   - 单页聚焦最具冲击力的单一核心跨越指标，使用 `.c-hammer-mega`（`8.2rem / 131px` 破屏巨锤）或 `.c-metric-hammer`，搭配 `.c-multiplier-bar`（`1x` 冷灰短基线条 vs `Nx` 贯通发光长条）或参数化 `"type": "multiplier_hammer"` 图表。

4. **要素四：端到端真实实战演示（声明式 `[data-live-demo]` 时序仿真器）**
   - 对核心产品/临床/业务工作流使用 `.c-live-demo[data-live-demo]`（内设 `[data-demo-play]` 播放/暂停键、`[data-demo-clock]` 毫秒计时器与多步 `.c-demo-step[data-demo-ms]`）。现场点击按钮或按 **`D` 键**即可流式回放或随时暂停展开全流，静止态与导出 PDF 默认 100% 完整可见。

5. **要素五：模块化章节拍照总览页（`bento-summary` / `.c-bento-grid`）**
   - 在核心篇章收尾或全篇实战汇总处，使用 `data-layout="bento-summary" data-page-role="summary"` 搭配 `.c-bento-grid`（`12` 列非对称跨行跨列拼图），浓缩为一屏适合现场观众举起手机拍照传播的“一图看懂”总览墙。

6. **要素六：5–8 分钟波浪式舞台节奏与 `reveal` 压轴惊喜揭幕**
   - 每隔 `5–8 分钟`（累计 `data-time` 约 `360s`）必须切换信息密度与叙事模式（`ARCH 硬核拆解` ⇄ `LIVE-DEMO 实战演示` ⇄ `PROOF 标杆实证` ⇄ `BENTO 拍照总览` ⇄ `REVEAL 悬念揭幕`），严禁连续 `>=6` 页高文字紧绷；压轴发布使用 `data-layout="reveal" data-page-role="reveal"` 天光聚光灯舞台。

## 2. MWG 1.0 现代 Web 平台契约与三大固定画布领域豁免（v3.1 核心升级）

- **浏览器支持策略（Browser Support Target）**：对齐 **`Baseline Widely Available`**，原生采用 `<meta name="color-scheme">`、CSS `light-dark()`、顶层非模态 `<dialog id="notes-drawer" popover="manual">`、`inert` 焦点边界隔离、`:focus-visible` 高对比焦点环、`@media (forced-colors: active)` 高对比度回退及 `@media (prefers-reduced-motion: no-preference)` 渐进开启动效；并以渐进增强方式启用 `document.startViewTransition()`、`hidden="until-found"`（支持 `Ctrl+F` 跨隐藏幻灯片与隐藏 Tab 自动跳页定位）及 `focusgroup="tablist nomemory"`。
- **编写幻灯片片段的无障碍硬约束**：
  1. 严禁在包含按钮、链接或可聚焦控件的容器上挂载 `aria-hidden="true"`，严禁使用正数 `tabindex`；
  2. 所有 `<button>` 必须具备可见文本或显式 `aria-label`（严禁仅靠 `title` 命名），严禁在无 `role` 的裸 `<div>`/`<span>` 上添加 `aria-label`；
  3. 所有 `<img>` 必须显式提供 `alt`（装饰图设 `alt=""`），数据表头统一使用 `<th scope="col">`，`[data-tab-target]` 不写冗余 `aria-controls`。
- **三大领域物理豁免（严禁套用通用流式网页规则破坏演示几何）**：
  1. **固定 `1920×1080` 画布与 `--deck-scale` 等比缩放**：豁免 `320px` 流式重排与禁固定高度规则，确保投影舞台、16:9 鸟瞰缩略图与 `20in × 11.25in` 打印 PDF 几何严格一致；
  2. **单文件离线 WebP Base64 内联媒体**：`standalone` 模式豁免外部多文件 `<picture>` / `srcset`，统一由 `build_standalone.py` 压缩为 `image/webp` Data URI；
  3. **多 `<section class="slide">` 各自保留独立 `<h1>`**：运行态通过 `inert` 与 `hidden="until-found"` 隔离非激活页，任一时刻可访问性树仅暴露当前页唯一 `<h1>`。

## 3. 版式原型路由树与 18 类参数化 SVG 引擎 (`scripts/svg_charts.py`)

| 舞台职责 / 信息拓扑 | 推荐原型 (`data-layout`) | 内置生成器 (`svg_charts.py`) / 核心舞台组件 | 参考文件 |
| :--- | :--- | :--- | :--- |
| 首尾殿堂舞台 / 篇章过渡 | `hero` / `section-divider` | `.keynote-bg-stage` + `keynote_pulse_wave` + `.is-single-line` / `.c-sec-numeral` | `references/layout-patterns.md` |
| 3秒巨锤宣言 / 基准碾压 | `billboard` / `focus` | `.c-hammer-mega` + `.c-multiplier-bar` / `multiplier_hammer` | `references/layout-patterns.md` |
| 端到端真实产品实战回放 | `bimodal-swimlane` / `split` | `.c-live-demo[data-live-demo]`（`D` 键回放/暂停） / `swimlane_dag` | `references/archetypes/arch-systems.md` |
| 拍照级模块化总览墙 | `bento-summary` | `data-page-role="summary"` + `.c-bento-grid`（`<=14` 非对称拼图格） | `references/layout-patterns.md` |
| One More Thing 压轴揭幕 | `reveal` | `data-page-role="reveal"` + `.c-reveal-kicker` 天光聚光舞台 | `references/layout-patterns.md` |
| 增长桥条形图 / 利润池矩阵 | `bar-cagr` / `mekko-matrix` | `bar_cagr_bridge`（椭圆CAGR弧） / `marimekko_matrix` | `references/archetypes/data-charts.md` |
| 三波次演进路线 / 进阶阶梯 | `horizon-roadmap` / `maturity-staircase` | `horizon_roadmap` S曲线 / `.c-staircase-grid` 四阶物理递升 | `references/archetypes/strategy-models.md` |
| 波特价值链 / 因果钩稽树 | `pathway` / `policy-grid` | `value_chain_porter` / `causal_kpi_tree`（正交圆角矢量箭头） | `references/archetypes/strategy-models.md` |
| 剪刀差 / 阶梯曲线 / 森林图 | `biostat-split` / `clinical-forest` | `scissors_divergence` / `kaplan_meier_step` / `forest_plot` | `references/archetypes/data-charts.md` |
| 瀑布归因桥 / 流量守恒桑基 | `waterfall-bridge` / `sankey-funnel` | `waterfall_bridge`（负值安全） / `sankey_flow`（端口堆叠） | `references/archetypes/data-charts.md` |
| 企业双翼总体架构 / 蜂群网 | `architecture-d1` / `agent-swarm` | `architecture_d1`（实线铆钉治理栓） / `agent_swarm_polar` | `references/archetypes/arch-systems.md` |
| 微图表记分卡 / 话术靶场 | `table1-scorecard` / `role-pitch` | `.c-table-editorial`（`th[scope=col]`） + `.c-sparkbar` + `.c-harvey` / `data-tabs` | `references/archetypes/data-charts.md` |

## 4. 强制五步构建、三轨审计与精修输出工作流

1. **四幕叙事与波浪节奏规划**：确定主题（`--theme`）与初始明暗模式（`--theme-mode dark|light|system`），生成首尾 16:9 双模高清背景图，规划四幕递进弧线、每 5–8 分钟的密度波峰/波谷切换及 `[data-live-demo]` / `bento-summary` / `reveal` 高潮落点。
2. **构建片段并零损耗编译**：编写符合 MWG 无障碍约束的 `<section class="slide">` 片段（严禁手抄 CSS/JS），调用 `scripts/build_standalone.py` 编译（背景图自动以 WebP 压缩内联）。
3. **执行 v3.1 双视角 × 波浪节律 × MWG 1.0 静态审计**：运行 `scripts/audit_deck.py <draft.html> --dual-audit` 核验 8 项 MWG 1.0 门禁、`[STAGE WAVE RHYTHM]`、分角色框/字门禁、矢量工艺与色彩熵。
4. **手术级精修与满分定稿**：修复所有告警，确认达成 **`[QA PASS] | Errors: 0, Warnings: 0`、`[MWG 1.0 PASS: 8/8 Gates]` 且 `Overall >= 90/100`**。
5. **精炼呈现终版交付物**：将终版单文件 HTML 展示给用户，聊天区保持精炼直达重点。
