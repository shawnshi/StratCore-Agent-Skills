---
name: tool-web-slide
description: 构建、底稿保真编译（Compile）、逆向拆包编辑与审计符合 MWG 1.0 无障碍规范的单文件交互式网页演示文稿（Standalone HTML Deck），并支持旁路导出高保真可编辑 PowerPoint（.pptx）与双向活公式证据工作簿（-sources.xlsx）。融合四幕叙事弧线、双屏演讲者控制台（Presenter View）、亮场纯粹纸质印本模式、32 类参数化 SVG 图谱、证据血缘与决策红队审计、真实 DOM 几何溢出探针及独立子代理视觉找茬闭环。当用户要求制作网页 PPT、HTML 幻灯片、发布会 Keynote、战略汇报课件、将既有报告编译为课件、修改存量 HTML 课件或导出可编辑 PPTX 时触发。
---
# Web Slide Builder (v4.2 Dual-Screen Stage, Paper Editorial, 32-Chart & Bidirectional XLSX Engine · Winning Clinical v4.0)

构建兼具麦肯锡可审计证据密度、发布会级舞台控场与 **GoogleChrome/modern-web-guidance (MWG 1.0)** 无障碍合规的单文件离线交互式网页演示文稿（Standalone HTML Deck），支持既有研究底稿零失真编译、两阶段 Ghost 故事线审批、零依赖原生 CDP DOM 溢出探测、独立子代理视觉质检，以及原生可编辑 `.pptx` 与活公式 `-sources.xlsx` 三件套联产。

## 任务路由矩阵（按场景选择唯一管线）

| 任务类型 | 标准执行路径 |
| :--- | :--- |
| **从零新建战略/发布会课件** | ≥8 页 `hybrid`/`leave-behind` 汇报优先通过多选 Checkpoint 锁定受众模态与 `storyline` 标题链（或先出 `status: "ghost"` 骨架） → 补齐 `dataPoints` 与 `decisionAudit`（[compile-and-audit.md](references/compile-and-audit.md)） → `build_standalone.py` 编译 → 四道 QA 门禁 |
| **将既有报告/草稿编译为课件 (`compile`)** | 盘点源稿 `compile.units`（标记 `critical` 限定条件与排序） → 核对算术（矛盾记入 `compile.corrections`，严禁静默改数或把关键条件丢进讲稿） → 编译 `DeckIR v4.1` → `audit_deck.py --strict`（校验 `CP-01..04`） |
| **读取或摘要存量 HTML 课件** | 运行 `python scripts/deck_text.py deck.html`（剥离 CSS/JS 与 Base64 载荷，节省 99% 上下文 Token），严禁直接读取 MB 级单文件源码 |
| **局部修改/增删存量 HTML 课件** | `unpack_deck.py deck.html -o work_dir/` → 编辑或 `--duplicate` 目标页 → `--clean-only` 清孤儿 → `build_standalone.py --project-dir work_dir/` → `audit_deck.py --baseline deck.html` |
| **联产可编辑 PPTX 与双向活公式账本** | 主交付件定稿后，运行 `python scripts/export_pptx.py dist/deck.html -o dist/deck.pptx` 与 `python scripts/export_sources_xlsx.py dist/deck.html -o dist/deck-sources.xlsx`；客户在 Excel 修改输入假设后运行 `python scripts/sync_from_xlsx.py --ir ir.json --xlsx dist/deck-sources.xlsx --write --rebuild-html dist/deck.html` 反向刷新 |

默认启用品牌中立主题（`swiss` 碳黑/克莱因蓝，或 `magazine` 社论风）；仅当明确指定卫宁健康 / WiNEX / WiNGPT 或临床专属风格时，读取 `built-in-skills/style-winning-clinical.md` 启用 `winning-clinical` 主题。

## 脚本工具链速查（路径相对于技能根目录）

| 脚本路径 | 核心参数与职责 |
| :--- | :--- |
| `scripts/build_standalone.py` | `--slides-html` / `--spec` / `--ir` / `--project-dir` `--theme` `--theme-mode` `--delivery-mode` (`hybrid`\|`stage`\|`leave-behind`\|`editorial`) `--emit-sources-xlsx` `--out`：基于 `_deck_ir.py` 编译 `DeckIR v4.2`（支持 `$include` 分片加载、`autoExecSummary` 执行摘要页、眉栏章节进度条、超长表格/卡片零截断自动续页、`#ws-deck-governance`）为单文件 HTML |
| `scripts/deck_text.py` | `deck.html [--json] [--check-placeholders]`：按页提取标题、正文、表格、SVG 标签与讲稿为轻量 Markdown，或扫描 `TODO`/`lorem`/省略占位符残留 |
| `scripts/unpack_deck.py` | `deck.html -o dir/` · `--duplicate dir slide_id` · `--clean-only dir`：将单文件 HTML（含内嵌治理账本）逆向还原为模块化工程目录、克隆单页或清理孤儿媒体 |
| `scripts/audit_deck.py` | `deck.html --dual-audit [--strict] [--baseline orig.html] [--dom-probe] [--screenshots-dir dir --slides all]`：MWG 1.0 门禁、波浪节律、`all()` 标题口径对账、`ast` 公式复算（`_deck_evidence.py`）、`CP-01..04` 编译保真与 `DA-01..07` 决策红队门（`_deck_compile.py`）及 CDP 真实 DOM 溢出探针 |
| `scripts/svg_charts.py` | 编译 `<script type="application/json" data-svg-chart>` 为 32 类双场语义色矢量图谱（含 `100%` 结构堆叠、多序列折线、分组柱图、边际成本曲线、独立比例尺条表、哑铃图、龙卷风敏感性模型、`architecture_d1` 演进态角标及 `tdr_diagram` 桥接） |
| `scripts/export_pptx.py` | `deck.html\|ir.json -o out.pptx [--layout-mode dom\|template\|ir]`：双栈原生导出器，支持跨零轴分段原生瀑布图、`100%` 堆叠/分组柱图、多序列折线、散点图、`ir` 模式多页签自动分页展开与 32 类 SVG 零空框矢量投影 |
| `scripts/export_sources_xlsx.py` | `deck.html\|ir.json [-o deck-sources.xlsx]`：导出分页证据溯源表、拓扑排序 `Calculations` Excel 活公式模型与 `A/B/C/E` 置信评级工作簿 |
| `scripts/sync_from_xlsx.py` | `--ir ir.json --xlsx deck-sources.xlsx [--write\|-o out.json] [--rebuild-html deck.html] [--rebuild-pptx deck.pptx] [--refresh-xlsx]`：从客户修订后的 Excel 账本反向读取输入假设与区间，拓扑重算派生公式并一键刷新课件三件套 |
| `scripts/verify_sources.py` | `ir.json [--write] [--timeout 15]`：按需显式调用的公网 `http/https` 信源原页摘录二次复核器（内置私网/重定向 SSRF 阻断） |
| `scripts/_ooxml_theme.py` + `sync_tokens.py` | 从单一真源 `references/theme-tokens.json` 加载 12 槽位色板并检验与内置主题样式表零漂移（`sync_tokens.py --check`），执行 OOXML 主题/字体/`<p:clrMap>`/`<p:grpSp>` 注入与几何 Linter |
| `scripts/test_unit.py` | 秒级纯 Python 架构与内核单元测试（全量 CDP/PPTX E2E 见 `scripts/test_web_slide_toolchain.py`） |
| `scripts/doctor.py` | `--full` / `--json`：单命令工程健康门禁（Python AST 语法与未用导入、全量 `subprocess.run` 超时门、7 份 JS `node --check`、Token 零漂移与 `resource-manifest.json` SHA-256 校验） |
| `scripts/apply_theme.js` | `node scripts/apply_theme.js deck.pptx theme.json`：Node 独立 CLI 包装器，委托 `scripts/_ooxml_theme.py` 完成安全主题色与字体注入 |

## 初稿必避十大静默陷阱（Fragment & Compiler Gotchas）

编写任何 HTML 片段或 SVG 图谱前，必须逐条遵守以下防崩溃约束（每条违规均会被 `audit_deck.py` 拦截）：

1. **严禁直接热修补编译产物**：绝不手工编辑或正则替换 `dist/deck.html`；一切修改必须在源片段或 `deck.spec.json` 中完成并重跑 `build_standalone.py`。
2. **严禁硬编码任何色值与通用颜色类**：幻灯片内禁止出现 `#hex`、`rgb()`、`hsl()` 及 `text-white`、`bg-slate-*` 等类名（破坏暗/亮双场切换）；统一使用 `.t-primary`、`.t-secondary`、`.t-muted`、`.t-accent`、`.t-indigo`、`var(--accent)`、`var(--text-muted)`。
3. **SVG `fill`/`stroke` 严禁引用渐变背景变量**：在 SVG 属性中写入 `var(--surface-card-bg)`、`var(--surface-elevated-bg)` 或 `linear-gradient()` 会导致图形渲染为纯黑死块；SVG 内部底色只能使用纯色语义变量 `var(--svg-card)`、`var(--svg-elevated)` 或 `var(--svg-surface)`。
4. **SVG 有效渲染字号与汉字字重上限**：SVG `<text>` 原始字号不得小于 `14`，且按 `font_size * (容器像素宽 / viewBox宽)` 折算后的屏幕等效字号不得小于 `15px`；SVG 内汉字 `font-weight` 严禁设为 `800`/`900`（发虚糊字），封顶 `700`，连线箭头必须使用 `<defs><marker>` 而非 `→`/`➔` 字符。
5. **严禁汉字伪斜体**：禁止在包含中文的标签或祖先容器上挂载 `.italic` 或 `font-style: italic`；西文专用斜体使用 `<span class="en-italic">`。
6. **相邻与同构防呆**：连续两页常规页不可共用相同 `data-layout`（`hero` 与 `section-divider` 除外），且连续 3 页不可共用同一 `visualArchetype`（`references/layouts.json` 将结构骨架与医疗垂类 `domainScope` 正交解耦）。
7. **分模态标题语法、全量数字对账与反水话铁律**：`hybrid`/`leave-behind` 常规页须用因果判断句（中文 `20–36` 字或英文 `30–95` 字符，禁冒号名词标签与连续 3 页同句式骨架 `A-09`），`<h1>` 中提及的**每一个**定量数字均必须在当页正文或图表中落盘，标题计数词（如“三大抓手”）须与正文结构项数一致（`A-04`），右侧解读卡片严禁复读左侧图表原数（`B-05`）；无信源数字一律设为 `placeholder`（禁编造整数）。
8. **去套娃容器上限与色彩熵克制**：常规页带框卡片（`.surface-card` 等）不超过 `8` 个（图表与对比行优先使用无框 `.stage-open` / `.c-open-row`）；高密度拼图页必须声明 `data-layout="bento-summary" data-page-role="summary"`（上限 `14` 格）。单页彩色语义族不超过 `3` 种，全篇使用玫瑰红警戒色（`.is-rose` / `--accent-rose`）的页数占比不超过 `25%`。
9. **MWG 1.0 无障碍铁律**：严禁内联 `on*` 事件；严禁正数 `tabindex`；严禁在含可聚焦控件的未 `inert` 容器上加 `aria-hidden="true"`；所有 `<button>` 必须有可见文本或 `aria-label`（仅靠 `title` 无效）；普通无 `role` 的 `<div>`/`<span>` 严禁挂 `aria-label`；所有 `<img>` 必须带 `alt`；`[data-tab-target]` 按钮不写冗余 `aria-controls`。
10. **必填演讲者逐字稿、保真编译与尾页禁令**：每页 `<section class="slide">` 必须填写非空 `data-notes` 与 `data-time="MM:SS"`（注意：`compile` 保真编译模式下严禁把 `critical` 限定条件塞进 `data-notes`，超长须拆页或改用表格/`data-tabs`）；声明 `data-evidence="required"` 的页面必须在 `<footer>` 内包含具名 `.source-note`；尾页严禁出现“谢谢大家 / 感谢聆听”。

## 六大舞台控场机制与 32 类参数化 SVG 路由

1. **四幕戏剧化叙事弧线与双屏舞台控场**：按 `痛点立靶 (pain) → 伪解法妥协 (compromise) → 破局揭示 (pivot/reveal) → 新图景实证 (vision)` 推进，每隔累计 `5–8 分钟`（约 `360s`）切换叙事模式；放映态 `#hud` 静止 `2.5s` 自动隐身（移至底部边缘或按 `H` 唤醒），按 `P` 键或访问 `?presenter=1` 启动 `BroadcastChannel` 双屏独立演讲者控制台（避免主屏泄露私密答辩口径）；`leave-behind` 亮场模式自动切换为纯白底 + 顶边墨线的纯粹纸质印本风格。
2. **三大固定画布领域豁免**：固定 `1920×1080` 逻辑画布与 `--deck-scale` 等比缩放（保障全屏、缩略图与 `20in × 11.25in` 打印 PDF 几何一致）；`standalone` 单文件 WebP Base64 内联；多 `<section class="slide">` 独立 `<h1>`（运行态由 `inert` 与 `hidden="until-found"` 隔离）。
3. **版式原型与 `svg_charts.py` 路由矩阵**：

| 舞台职责 / 信息拓扑 | 推荐 `data-layout` | 内置生成器 (`data-svg-chart`) / 核心舞台组件 | 规范参考 |
| :--- | :--- | :--- | :--- |
| 首尾巨幕 / 篇章过渡 / 零框满出血 | `hero` / `section-divider` / `full-bleed-media` / `split-photo-bleed` / `blackout-statement` | `.keynote-bg-stage` + `.bleed-media-layer` / `.split-bleed-visual` / `.blackout-claim` + `data-step` 渐进揭示 / `data-morph-id` Magic Move | `references/layout-patterns.md` |
| 3秒巨锤宣言 / 倍率碾压 | `billboard` / `focus` | `.c-hammer-mega` + `.c-multiplier-bar` / `multiplier_hammer` | `references/layout-patterns.md` |
| 端到端产品/临床实战回放 / BPMN 泳道 | `bimodal-swimlane` / `split` | `.c-live-demo[data-live-demo]`（`D` 键回放） / `swimlane_dag`（含 BPMN start/end/subprocess/XOR/AND/OR 网关、边标签与回流绕行） / `workstation_copilot_ui` | `references/archetypes/arch-systems.md` |
| 拍照级模块化总览墙 | `bento-summary` | `data-page-role="summary"` + `.c-bento-grid`（`<=14` 非对称拼图格） | `references/layout-patterns.md` |
| 压轴揭幕 / 增长与利润池 | `reveal` / `bar-cagr` / `mekko-matrix` | `.c-reveal-kicker` / `bar_cagr_bridge` / `marimekko_matrix` | `references/archetypes/data-charts.md` |
| 演进路线 / 甘特排期 / 价值链 / 因果树 | `horizon-roadmap` / `gantt-schedule` / `pathway` / `policy-grid` | `horizon_roadmap`（支持 `date` 轴与折行） / `gantt_schedule` / `.c-staircase-grid` / `value_chain_porter` / `causal_kpi_tree` | `references/archetypes/strategy-models.md` |
| 金字塔层级 / 多级思维导图 | `pyramid-hierarchy` / `mind-map` | `pyramid_hierarchy` / `mind_map_radial` | `references/archetypes/strategy-models.md` |
| 剪刀差 / 生存曲线 / 森林图 / 燃尽图 | `biostat-split` / `clinical-forest` / `burndown-chart` | `scissors_divergence` / `kaplan_meier_step` / `forest_plot` / `burndown_chart` | `references/archetypes/data-charts.md` |
| 瀑布归因 / 桑基流 / 架构演进网 / 集成拓扑 | `waterfall-bridge` / `sankey-funnel` / `architecture-d1` / `deployment-topology` | `waterfall_bridge` / `sankey_flow` / `architecture_d1`（支持 `lifecycle: retain\|wrap\|build\|retire` 演进角标） / `deployment_topology` / `agent_swarm_polar` | `references/archetypes/arch-systems.md` |
| 数据模型 ER / 交互时序图 | `er-schema` / `sequence-diagram` | `er_schema`（Crow's Foot 基数） / `sequence_diagram`（生命线与 alt/loop 片段） | `references/archetypes/arch-systems.md` |
| 四象限甜点区 / 多维能力雷达 | `quadrant-sweetspot` / `emr-radar` | `quadrant_sweetspot` / `radar_polygon` | `references/archetypes/strategy-models.md` |
| 微图表记分卡 / 独立比例尺条表 / 多视角切换 | `table1-scorecard` / `bar-table` / `role-pitch` | `.c-table-editorial`（`th[scope=col]`） + `bar_table` / `.c-sparkbar` + `.c-harvey` / `data-tabs` | `references/archetypes/data-charts.md` |
| 前后跃迁差距 / ROI 驱动假设与龙卷风敏感性 | `dumbbell-gap` / `estimate-model` | `dumbbell_gap` / `estimate_model`（驱动表 + 双向龙卷风图） + `marks`/`outline` 编号联动 | `references/archetypes/data-charts.md` |
| 结构份额迁移 / 多情景折线 / 分组对标 / 边际成本曲线 | `exec-summary` / `bar-cagr` / `biostat-split` | `role: "exec-summary"` 自动摘要页 + `stacked_bar_100` / `multi_line`（2–6 序列末端防撞直标） / `grouped_bar` / `cost_curve`（不等宽降本杠杆曲线） | `references/archetypes/data-charts.md` |

## 强制四步构建与对抗式质检工作流（4-Gate QA Loop）

初次编译几乎必然存在局部留白失衡、窄栏挤压或潜在裁切，必须把 QA 当作主动找茬而非走过场确认：

1. **构建与编译**：编写符合上述十大陷阱防呆规则的源片段或 JSON Spec，调用 `python scripts/build_standalone.py` 编译单文件 HTML（存量修订走 `deck_text.py` → `unpack_deck.py` → 修改单页 → `build_standalone.py --project-dir`）。
2. **执行内容占位符与真实 DOM 盒子探针审计**：
   ```bash
   python scripts/deck_text.py dist/deck.html --check-placeholders
   python scripts/audit_deck.py dist/deck.html --dual-audit --strict --dom-probe --screenshots-dir intermediate/shots --slides all
   ```
   若为存量课件局部修订，追加 `--baseline orig.html` 屏蔽未改动历史页既有告警。根据报错中的 `-> Fix:` 处方回写源片段重编，直至 `Errors: 0, Warnings: 0`、`[MWG 1.0 PASS: 8/8 Gates]` 且 `Overall >= 90/100`。
3. **独立子代理视觉找茬（Fresh-Eyes Subagent Visual QA，必选）**：只要渲染出了 `intermediate/shots/slide-*.png`（哪怕只有 2–3 页），优先委派未参与代码编写的独立子代理（或独立看图审查轮次）逐张检查截图，对抗式排查：
   - 文本在卡片或画布边缘被截断、`scrollHeight` 隐性溢出、正文与底部 `<footer>` 贴死或重叠；
   - 标题折行超过 2 行、相邻同型页标题基线高度漂移、数值与单位跨行拆碎；
   - 卡片间距不均（局部大片空洞而另一侧拥挤）、暗色背景下低对比度图标或灰字。
   发现问题后回改源片段、重编并仅复验受影响页面，直至视觉零瑕疵。
4. **交付呈现（含按需 `.pptx` 双模导出）**：输出终版单文件 HTML（若用户需要内部流转改字版本，同步运行 `scripts/export_pptx.py` 输出 `.pptx`），聊天回复保持精炼直给结论。
