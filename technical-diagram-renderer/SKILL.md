---
name: technical-diagram-renderer
description: 将系统关系或科研/流程描述规范化为JSON，按独立架构图、MWG 1.0网页PPT双场组件或Nature/IEEE顶刊物理栏宽三轨配置，渲染经真实文本包围盒与安全门禁校验的SVG/PDF/高分PNG及单向.drawio文件。
---

# Technical Diagram Renderer

将已确认的系统拓扑、数据流或科研流程规范化为可追溯 JSON，并按目标媒介输出生产级静态 SVG、嵌入字体的矢量 PDF、精确物理 DPI 位图或基础可编辑 `.drawio` 文件。

## 工作流

1. 确认受众、媒介轨道（`--profile`）、图的目的、必须保留的节点和已证实关系。只有缺失信息会改变拓扑或交付轨道时才提最小问题；假设必须标为假设，不能画成既定事实。
2. 选择目标媒介轨道（`--profile`）：
   - `standalone`（默认）：通用独立技术图，支持 Style 1–7 经 WCAG 对比度校准的主题色板与自适应画布。
   - `web-slide`：面向网页演示文稿（对齐 MWG 1.0 / `DESIGN.md` / `tool-web-slide`），剥离不透明底板与重复页头，全量输出 `var(--svg-card)` / `var(--text-primary)` / `var(--accent)` 等双场光学语义变量（支持 `light-dark()` 零闪烁切换），实例级哈希作用域隔离 `#tdr-<uid>`，锁死最小字号 `>=14px`（`1920x1080` 舞台等效 `>=15px`）、汉字字重 `<=700` 与圆角正交弯头。
   - `journal-single` / `journal-double`：面向顶刊论文投稿（单栏 `89 mm` / 双栏 `183 mm` 物理宽度锁），采用 `6–8 pt` 无衬线字阶、`0.75 pt` 均匀线宽、双色盲正交色板（Protan/Deutan 可辨 + 虚实线双重编码）、面板标号（`--panel-label a`）、`_{下标}` / `^{上标}` 排版及 CONSORT/PRISMA `exclusion` 侧向排除框。
3. 选择输入模式并读取 [输入契约](references/input-schema.md)：
   - 系统与工程图：`architecture`、`data-flow`、`deployment-topology`（DMZ/VPC 分区与主备链路）、`flowchart`（含 `exclusion` 旁路框；传入 `lanes` 时转泳道）、`swimlane`（跨角色 BPMN 泳道与网关）、`sequence`（支持 `fragments` 与 `activate`）、`state-machine`、`er-diagram`（原生 Crow's Foot 基数标记）、`use-case`。
   - 战略与项目管理图：`quadrant`（2×2 矩阵）、`pyramid`（防截断塔尖金字塔）、`radar`（极坐标雷达）、`mind-map`（多级思维导图）、`sankey`（流量守恒桑基）、`timeline`（时间轴与 `roadmap`/`phases` 路线图）、`gantt`（排期与依赖甘特）、`burndown`（迭代燃尽曲线）。
   - 语义适配覆盖输入契约声明的元素；复杂专业 CAD/EDA/全集 BPMN 2.0 仍需专用工具及人工审查。
4. 在 `standalone` 轨道下从 1–7 号样式中选择风格（`web-slide` 与 `journal-*` 自动接管专属光学/出版令牌）。先读 [样式与图型矩阵](references/style-diagram-matrix.md)，仅在需要精确视觉控制时再读对应样式文件、[布局规范](references/svg-layout-best-practices.md) 与 [图标规范](references/icons.md)。Style 8 仅为设计参考，生成器不接受该值。
5. 将输入保存为 UTF-8 JSON 文件，通过统一入口完成语义规范化、自动布局、渲染、真实文本包围盒验证和原子发布：

   ```bash
   # 网页 PPT 双场内联组件
   python scripts/render-diagram.py \
     --type architecture \
     --profile web-slide \
     --input input.json \
     --output output/slide-arch \
     --formats svg,json \
     --validate

   # 顶刊单栏 89mm 矢量 PDF + 600 DPI 位图
   python scripts/render-diagram.py \
     --type flowchart \
     --profile journal-single \
     --panel-label a \
     --input study-flow.json \
     --output output/fig1a \
     --formats svg,pdf,png,json \
     --dpi 600 \
     --validate
   ```

   统一入口限制输入为 2 MiB、嵌套深度 64 层、单集合 2000 项；规范化后最多 500 个节点、2000 条关系。生成、验证或转换子进程各限时 60 秒，字体探测限时 10 秒；超限或超时拒绝发布，不静默截断。异常与可处理的中断触发发布回滚。

   不把未经信任的 JSON 直接拼接进 shell 命令，也不使用 `--no-validate` 交付成品。`generate-from-template.py` 是内部低层生成器，普通任务不要绕过统一入口。
6. 按 [输出 QA](references/output-qa.md) 核验退出状态、2D 文本包围盒零裁切、PDF 字体子集嵌入（零 Type 3 字体）、PNG `pHYs` 物理 DPI、关系方向、文字可读性与图例虚实线同步，并对成品执行真实渲染视觉复核。校验失败时修正输入后重新生成，不手工掩盖错误。
7. 默认交付 SVG、作为事实来源的规范化 JSON 和简短 QA 结果；论文投稿场景按需交付 `svg,pdf,png,json`；用户明确要求后续手工改图时追加 `drawio`。

## 能力边界

- 适合小到中型架构图、机制示意图、CONSORT/PRISMA 研究流程图与汇报舞台图；超大规模网络、竣工图、正式安全拓扑仍需专业 CAD/EDA 工具及人工审查。
- `.drawio` 是规范化 JSON 到基础 mxGraph 的单向导出，不保证双向 round-trip，交付前须在 diagrams.net 中人工检查。
- 不输出 Visio、Mermaid 或交互脚本图，不使用名称或配色暗示第三方品牌官方背书。
- 保留用户的术语、边界和不确定性；不得擅自补充未证实的系统、接口、样本量或数据流。
