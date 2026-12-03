---
name: tool-web-slide
description: 构建、逆向拆包编辑与审计符合 MWG 1.0 无障碍规范的单文件交互式网页演示文稿（Standalone HTML Deck），并支持旁路导出高保真可编辑 PowerPoint（.pptx）。融合四幕叙事弧线、light-dark() 双场光学色板、18 类参数化 SVG 图谱、真实 DOM 几何溢出探针与独立子代理视觉找茬闭环。当用户要求制作网页 PPT、HTML 幻灯片、发布会 Keynote、战略汇报课件、修改存量 HTML 课件或双模导出可编辑 PPTX 时触发。
---
# Web Slide Builder (v3.4 Live DOM-Geometry PPTX Bridge & DESIGN.md v2.10.0 Edition)

构建兼具麦肯锡因果论证密度、发布会级舞台控场与 **GoogleChrome/modern-web-guidance (MWG 1.0)** 无障碍合规的单文件离线交互式网页演示文稿（Standalone HTML Deck），支持存量单文件 HTML 无损拆包修订、零第三方依赖原生 CDP 无头浏览器 DOM 盒子溢出探测、独立子代理视觉质检及原生可编辑 `.pptx` 双栈旁路导出。

## 任务路由矩阵（按场景选择唯一管线）

| 任务类型 | 标准执行路径 |
| :--- | :--- |
| **从零新建演示文稿** | 规划四幕波浪节律 → 编写 `<section class="slide">` 源片段或 `deck.spec.json` → `build_standalone.py` 编译 → 四道 QA 门禁 |
| **读取或摘要存量 HTML 课件** | 运行 `python scripts/deck_text.py deck.html`（剥离 CSS/JS 与 Base64 载荷，节省 99% 上下文 Token），严禁直接读取 MB 级单文件源码 |
| **局部修改/增删存量 HTML 课件** | `unpack_deck.py deck.html -o work_dir/` → 编辑或 `--duplicate` 目标页 → `--clean-only` 清孤儿 → `build_standalone.py --project-dir work_dir/` → `audit_deck.py --baseline deck.html` |
| **附带交付客户可编辑 PPTX** | 主交付件定稿后，运行 `python scripts/export_pptx.py dist/deck.html -o dist/deck.pptx`（自动注入 OOXML 12 槽位主题色与 2x 高清图谱） |

默认启用品牌中立主题（`swiss` 碳黑/克莱因蓝，或 `magazine` 社论风）；仅当明确指定卫宁健康 / WiNEX / WiNGPT 或临床专属风格时，读取 `built-in-skills/style-winning-clinical.md` 启用 `winning-clinical` 主题。

## 脚本工具链速查（路径相对于技能根目录）

| 脚本路径 | 核心参数与职责 |
| :--- | :--- |
| `scripts/build_standalone.py` | `--slides-html` / `--spec` / `--project-dir` `--theme` `--theme-mode` `--out`：四档字宽校准、数值单位 `.nowrap` 绑定、防越界媒体内联与单文件编译 |
| `scripts/deck_text.py` | `deck.html [--json] [--check-placeholders]`：按页提取标题、正文、表格、SVG 标签与讲稿为轻量 Markdown，或扫描 `TODO`/`lorem`/省略占位符残留 |
| `scripts/unpack_deck.py` | `deck.html -o dir/` · `--duplicate dir slide_id` · `--clean-only dir`：将单文件 HTML 逆向还原为模块化工程目录、克隆注册单页或清理孤儿媒体 |
| `scripts/audit_deck.py` | `deck.html --dual-audit [--strict] [--baseline orig.html] [--dom-probe] [--screenshots-dir dir --slides all]`：MWG 1.0 门禁、波浪节律、差分基线、零依赖 CDP 真实 DOM 溢出探针与无遮挡截图 |
| `scripts/svg_charts.py` | 编译 `<script type="application/json" data-svg-chart>` 为 18 类自适应语义色矢量图谱 |
| `scripts/export_pptx.py` | `deck.html -o out.pptx [--layout-mode dom\|template] [--theme ...] [--theme-mode ...] [--no-raster]`：通过原生 CDP 实时采集 1920×1080 DOM 几何坐标、`<img>` 转码、多页签展开及 2x 高清图谱裁切，经 `pptxgenjs` + `_ooxml_theme.py` 生成原生主题色（`<p:clrMap>`）绑定且支持一键换肤的 `.pptx` |
| `scripts/_ooxml_theme.py` | 单点真源 OOXML 主题引擎：与 `assets/*.css` 对齐 12 槽位色板、`majorFont`/`minorFont`（含 `<a:ea>`）及 `slideMaster1.xml` `<p:clrMap>` 暗/亮极性注入，内置 Zip-Slip、XXE 与 `<a:srgbClr>` 校验 |
| `scripts/apply_theme.js` | `node scripts/apply_theme.js deck.pptx theme.json`：Node 独立 CLI 包装器，委托 `scripts/_ooxml_theme.py` 完成安全主题色与字体注入 |

## 初稿必避十大静默陷阱（Fragment & Compiler Gotchas）

编写任何 HTML 片段或 SVG 图谱前，必须逐条遵守以下防崩溃约束（每条违规均会被 `audit_deck.py` 拦截）：

1. **严禁直接热修补编译产物**：绝不手工编辑或正则替换 `dist/deck.html`；一切修改必须在源片段或 `deck.spec.json` 中完成并重跑 `build_standalone.py`。
2. **严禁硬编码任何色值与通用颜色类**：幻灯片内禁止出现 `#hex`、`rgb()`、`hsl()` 及 `text-white`、`bg-slate-*` 等类名（破坏暗/亮双场切换）；统一使用 `.t-primary`、`.t-secondary`、`.t-muted`、`.t-accent`、`.t-indigo`、`var(--accent)`、`var(--text-muted)`。
3. **SVG `fill`/`stroke` 严禁引用渐变背景变量**：在 SVG 属性中写入 `var(--surface-card-bg)`、`var(--surface-elevated-bg)` 或 `linear-gradient()` 会导致图形渲染为纯黑死块；SVG 内部底色只能使用纯色语义变量 `var(--svg-card)`、`var(--svg-elevated)` 或 `var(--svg-surface)`。
4. **SVG 有效渲染字号与汉字字重上限**：SVG `<text>` 原始字号不得小于 `14`，且按 `font_size * (容器像素宽 / viewBox宽)` 折算后的屏幕等效字号不得小于 `15px`；SVG 内汉字 `font-weight` 严禁设为 `800`/`900`（发虚糊字），封顶 `700`，连线箭头必须使用 `<defs><marker>` 而非 `→`/`➔` 字符。
5. **严禁汉字伪斜体**：禁止在包含中文的标签或祖先容器上挂载 `.italic` 或 `font-style: italic`；西文专用斜体使用 `<span class="en-italic">`。
6. **相邻内容页禁止重复同一 `data-layout`**：连续两页常规页不可共用相同的 `data-layout`（`hero` 与 `section-divider` 除外），须在 `split`、`bimodal-swimlane`、`table1-scorecard`、`pathway`、`bento-summary` 等原型间交替切换。
7. **分角色标题语法与字数硬边界**：常规页（`data-page-role="content"`）`<h1>` 须为 `20–36` 字麦肯锡因果判断句（含“重构/压降/打通/跃升/阻断”等因果动词，严禁“背景分析：”式短名词冒号标签）；若需使用 `6–18` 字悬念短句，必须显式声明 `data-page-role="pivot" | "reveal" | "breather"`。
8. **去套娃容器上限与色彩熵克制**：常规页带框卡片（`.surface-card` 等）不超过 `8` 个（图表与对比行优先使用无框 `.stage-open` / `.c-open-row`）；高密度拼图页必须声明 `data-layout="bento-summary" data-page-role="summary"`（上限 `14` 格）。单页彩色语义族不超过 `3` 种，全篇使用玫瑰红警戒色（`.is-rose` / `--accent-rose`）的页数占比不超过 `25%`。
9. **MWG 1.0 无障碍铁律**：严禁内联 `on*` 事件；严禁正数 `tabindex`；严禁在含可聚焦控件的未 `inert` 容器上加 `aria-hidden="true"`；所有 `<button>` 必须有可见文本或 `aria-label`（仅靠 `title` 无效）；普通无 `role` 的 `<div>`/`<span>` 严禁挂 `aria-label`；所有 `<img>` 必须带 `alt`；`[data-tab-target]` 按钮不写冗余 `aria-controls`。
10. **必填演讲者逐字稿与尾页禁令**：每页 `<section class="slide">` 必须填写非空 `data-notes`（答辩口径，溢出的长段正文一律下沉至此）与 `data-time="MM:SS"`；声明 `data-evidence="required"` 的页面必须在 `<footer>` 内包含 `.source-note`；尾页严禁出现“谢谢大家 / 感谢聆听”。

## 六大舞台控场机制与 18 类参数化 SVG 路由

1. **四幕戏剧化叙事弧线**：按 `痛点立靶 (pain) → 伪解法妥协 (compromise) → 破局揭示 (pivot/reveal) → 新图景实证 (vision)` 推进，每隔累计 `5–8 分钟`（约 `360s`）切换叙事模式（`ARCH` ⇄ `LIVE-DEMO` ⇄ `PROOF` ⇄ `BENTO` ⇄ `REVEAL`），严禁连续 6 页高文字密度架构平铺。
2. **三大固定画布领域豁免**：固定 `1920×1080` 逻辑画布与 `--deck-scale` 等比缩放（保障全屏、缩略图与 `20in × 11.25in` 打印 PDF 几何一致）；`standalone` 单文件 WebP Base64 内联；多 `<section class="slide">` 独立 `<h1>`（运行态由 `inert` 与 `hidden="until-found"` 隔离）。
3. **版式原型与 `svg_charts.py` 路由矩阵**：

| 舞台职责 / 信息拓扑 | 推荐 `data-layout` | 内置生成器 (`data-svg-chart`) / 核心舞台组件 | 规范参考 |
| :--- | :--- | :--- | :--- |
| 首尾巨幕 / 篇章过渡 | `hero` / `section-divider` | `.keynote-bg-stage` + `keynote_pulse_wave`（全篇限用 <=3 次） + `.is-single-line` / `.c-sec-numeral` | `references/layout-patterns.md` |
| 3秒巨锤宣言 / 倍率碾压 | `billboard` / `focus` | `.c-hammer-mega` + `.c-multiplier-bar` / `multiplier_hammer` | `references/layout-patterns.md` |
| 端到端产品/临床实战回放 | `bimodal-swimlane` / `split` | `.c-live-demo[data-live-demo]`（`D` 键回放） / `swimlane_dag` / `workstation_copilot_ui` | `references/archetypes/arch-systems.md` |
| 拍照级模块化总览墙 | `bento-summary` | `data-page-role="summary"` + `.c-bento-grid`（`<=14` 非对称拼图格） | `references/layout-patterns.md` |
| 压轴揭幕 / 增长与利润池 | `reveal` / `bar-cagr` / `mekko-matrix` | `.c-reveal-kicker` / `bar_cagr_bridge` / `marimekko_matrix` | `references/archetypes/data-charts.md` |
| 演进路线 / 价值链 / 因果树 | `horizon-roadmap` / `pathway` / `policy-grid` | `horizon_roadmap` / `.c-staircase-grid` / `value_chain_porter` / `causal_kpi_tree` | `references/archetypes/strategy-models.md` |
| 剪刀差 / 生存曲线 / 森林图 | `biostat-split` / `clinical-forest` | `scissors_divergence` / `kaplan_meier_step` / `forest_plot` | `references/archetypes/data-charts.md` |
| 瀑布归因 / 桑基流 / 架构网 | `waterfall-bridge` / `sankey-funnel` / `architecture-d1` | `waterfall_bridge` / `sankey_flow` / `architecture_d1` / `agent_swarm_polar` | `references/archetypes/arch-systems.md` |
| 四象限甜点区 / 多维能力雷达 | `quadrant-sweetspot` / `emr-radar` | `quadrant_sweetspot` / `radar_polygon` | `references/archetypes/strategy-models.md` |
| 微图表记分卡 / 多视角切换 | `table1-scorecard` / `role-pitch` | `.c-table-editorial`（`th[scope=col]`） + `.c-sparkbar` + `.c-harvey` / `data-tabs` | `references/archetypes/data-charts.md` |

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
