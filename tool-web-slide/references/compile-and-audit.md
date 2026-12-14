# 证据血缘、底稿保真编译（Compile）、执行摘要自动生成与双向活公式契约 (v4.2)

本规范定义 `DeckIR v4.2`（[deck-ir.schema.json](deck-ir.schema.json)）中 `storyline`（含 `autoExecSummary` 与 `sections` 进度锚点）、`$include` 模块化分片、`sources`、`dataPoints`、`compile`、`decisionAudit` 及 `sync_from_xlsx.py` 双向同步机制。

---

## 1. 分模态挂载矩阵（`data-delivery-mode`）

| 治理模块 | `leave-behind`（院务会/董事会留存决策稿） | `hybrid`（战略演讲兼留存稿） | `stage` / `editorial`（发布会/画册） |
| :--- | :--- | :--- | :--- |
| **`storyline` 金字塔闭合 (`SL-01`)** | 声明即强制双向闭合 | 声明即强制双向闭合 | 豁免 |
| **`dataPoints` & `ast` 公式复算 (`EV-*`)** | 推荐全量绑定；`calc` 误差 `>1%` 直接阻断 | 按需绑定；声明即校验 | 豁免 |
| **`decisionAudit` 红队门 (`DA-01..07`)** | **DeckIR 强制启用**（非建议稿设 `exemptReason`） | 声明即完整校验 | 豁免 |
| **`compile` 保真编译门 (`CP-01..04`)** | 源稿转制时强制启用（替代 `decisionAudit`） | 源稿转制时强制启用 | 按需启用 |
| **`<deck>-sources.xlsx` 活公式账本** | 通过 `--emit-sources-xlsx` 或 `export_sources_xlsx.py` 交付 | 按需导出 | 不生成 |

---

## 2. 结构化数据点与活公式账本（`sources[]` + `dataPoints[]`）

- **杜绝无源裸编**：任何无可靠信源且无法由已溯源输入推导的数字，必须在块内声明为 `{"placeholder": true, "label": "待采集 2026 门诊日均处方量"}`，页面自动挂载 `ILLUSTRATIVE — DATA NEEDED` 警示贴纸并在 XLSX 账本中黄色高亮。
- **信源四级分类（`EV-TIER-01..04`）**：
  - `T1`：国家统计局/卫健委/医保局公报、监管文件、上市公司财报、同行评审论文、客户自身生产库导出；
  - `T2`：权威行业学会、知名研究机构、规范抽样调研；
  - `T3`：媒体二手转引（必须填写 `cites` 指明一手出处，优先追查一手源）；
  - `T4`：**严禁用于定量指标**（厂商自吹营销稿、SEO 聚合博客、未注明出处的网帖）。
- **安全公式复算与 Excel 联动（`EV-CALC-01`）**：
  - 派生值与团队估算（`estimate: true`）须提供只含 `dataPoints` ID 与 `+ - * / ()` 的 `calc`（如 `"(rev_after - rev_base) / rev_base * 100"`）及 `assumptions[]`；
  - 页面展示 `estimate: true` 指标时，必须同步呈现 `slide.basis[]`（底部卡片条）、`slide.assumptions[]` 或 `equation` / `estimate_model` 块；
  - 独立公式页（`kind: "equation"`）至少包含 **3 个底层驱动输入**且不可仅为纯加减法（`EV-EQ-01` / `B-13`），单步比值请直接放在图表页底部 `basis` 条中。

---

## 3. 既有底稿保真编译协议（`compile` · `CP-01..04`）

当用户提供**已完成的研究报告、战略备忘录或存量草稿 PPT**，要求转制为本技能格式时，**源底稿是唯一事实源**：

1. **选择变体（`compile.variant`）**：
   - `restyle`（默认推荐）：保持源稿页序与“一页一结论”映射，仅升级版式、参数化图谱与标题凝练度；单页装不下时只拆分为 `(1/2)` 续页，绝不合并两页。
   - `restructure`：保持结论、限定条件与数字不变，允许按金字塔结构重排章节与图表形式。
2. **盘点决策单元（`compile.units[]` · `CP-01`）**：动笔前先列出源稿所有核心结论、**前置限定条件**（如“仅在不追溯既往三年医保飞检前提下”）、支撑数字、备选方案排序与止损阈值。标记 `critical: true` 的单元必须全部落入主干可见页，**严禁为凑字数上限把关键限定词丢进 `data-notes` 讲稿或附录**。
3. **无源数字确认（`compile.untraceable[]` · `CP-02`）**：源稿中找不到底层证据也无法复算的关键数字，不得伪造公式“洗白”，须向用户确认并在 `ack` 中记录处理意见。
4. **反静默纠偏（`compile.corrections[]` · `CP-03`）**：若源稿自身图表与正文算术矛盾，严禁静默改数；必须核实口径确属同一维度后，在 `corrections` 记录 `unitId / sourceLoc / was / now / why / evidence / affects[]`，并同步修正 `affects` 中的摘要页与正文页。

---

## 4. 决策红队审计门（`decisionAudit` · `DA-01..07`）

在编写 `leave-behind` 战略决策课件正文前，以挑剔买方（院长/CFO/投委会）视角对自身建议执行 7 步压力测试并写入 `decisionAudit`：

1. **`constraints`（`DA-01`）**：列出资金上限、医保/信创合规红线、工期及已知逆风成本；若某项成本未计入主标题口径，必须写明 `effect` 及披露页 `slideIds`。
2. **`alternatives`（`DA-02`）**：测试怀疑论者最可能提出的保守/分期/轻量替代方案，给出量化对比理由并设置 `triage: "body" | "backup" | "drop"`。
3. **`failureThreshold`（`DA-03`）**：找出最敏感驱动因子及令建议失效的临界翻转值（如 `"临床采纳率低于 35% 时 ROI 转负"`）。
4. **`consistency`（`DA-04`）**：确保主标题与高管摘要未超出硬约束下的基准测算支撑范围，且至少有 1 项审计发现在主干页（`triage: "body"`）正面回应。
5. **`cases`（`DA-05`）**：在主干页同步呈现 `base`（基准情景）与 `stress`（压力情景）核心结果。
6. **`gates`（`DA-06`）**：在实施路线图或收官下一步页落盘 **2–5 个量化决策闸门**（监控指标 `metric`、带数字的触发阈值 `threshold`、检查节点 `when`、触发动作 `response`）。
7. **`gap`（`DA-07`）**：若基准情景未达目标，在主干页列出经测算的填平选项 `closers[]` 并标注 `recommended: true`。

---

## 5. 长报告分片加载、执行摘要实体化与 Excel 反向回写（v4.2 新增）

1. **模块化分片拼装（`$include`）**：30+ 页大型项目可将各工作流拆分为受控子文件，在 `slides[]`、`dataPoints[]` 或 `sources[]` 中使用 `{"$include": "./sections/ws1-clinical.json"}`（内置路径越界与循环引用阻断）。
2. **`storyline` 自动编译 `exec-summary` 页与眉栏章节锚点**：设置 `storyline.autoExecSummary: true`（或显式添加 `role: "exec-summary"` 空块页）将由 `governingThought` 与 `execSummary[]` 自动生成带支撑页码区间（如 `P03–P05`）的执行摘要页；声明 `storyline.sections`（或 ≥2 个 `execSummary` 章节）时，`leave-behind`/`hybrid` 正文页眉右侧自动渲染 `.c-section-tracker` 章节进度高亮锚点（`stage` 模式自动隐藏）。
3. **超限数据零截断自动续页**：`table`/`scorecard_table`/`cards`（`>8` 行）、`from_to`（`>6` 行）与 `bento`（`>12` 项）不再静默截断，编译器自动拆分为 `（1/K）` 与 `（续 2/K）` 续页并同步传播 `slideIds`；`--layout-mode ir` 导出 PPTX 时自动将多页签 `tabs` 展开为独立续页。
4. **Excel → DeckIR 反向回写（`sync_from_xlsx.py`）**：客户或项目经理在 `<deck>-sources.xlsx` 修改蓝色底层假设或敏感性区间后，运行 `python scripts/sync_from_xlsx.py --ir ir.json --xlsx deck-sources.xlsx --write --rebuild-html dist/deck.html --rebuild-pptx dist/deck.pptx --refresh-xlsx`，自动按拓扑顺序重算所有 `calc` 派生指标并一键同步三件套。
