# Web Slide 构建、存量拆包、DOM 几何探针、独立子代理质检与双栈交付契约 (v3.4)

本契约定义 `build_standalone.py`、`deck_text.py`、`unpack_deck.py`、`svg_charts.py`、`audit_deck.py`、`export_pptx.py`、`_ooxml_theme.py`、`apply_theme.js` 与 `_cdp_host.py`（v3.4）的全生命周期闭环与交付验收标准。

## 1. 源件唯一性铁律（严禁热修补编译产物）

- 编译产出的单文件 HTML（`dist/*.html`）仅作为交付制品，**严禁直接手工编辑或用正则热修补已编译的单文件 HTML**。
- 任何文案、样式、布局或无障碍修复，必须回写至上游源片段（`slides.html`、`src/slides/*.html` 或 `deck.spec.json`），再重新运行 `scripts/build_standalone.py` 编译。
- 修改存量单文件 HTML 课件时，必须先运行 `scripts/deck_text.py` 读取摘要，再通过 `scripts/unpack_deck.py` 逆向拆包为工程目录后按页修改。

## 2. 浏览器兼容基线与三大固定画布领域豁免

- **浏览器支持基线**：对齐 **`Baseline Widely Available`**（`<meta name="color-scheme">`、CSS `light-dark()`、顶层 `<dialog popover="manual">`、`inert`、WebP Data URI），渐进增强启用 `document.startViewTransition()`、`hidden="until-found"` 全文检索跳页及 `focusgroup="tablist nomemory"`。
- **三大领域物理豁免**：
  1. **固定 `1920×1080` 逻辑画布与 `--deck-scale` 等比缩放**：豁免通用流式文档 `320px` 重排限制，确保投影舞台、鸟瞰缩略图与 `20in × 11.25in` 导出 PDF 几何零漂移。
  2. **Standalone 单文件 WebP Base64 内联媒体**：由 `build_standalone.py` 统一压缩内联（并支持由 `unpack_deck.py` 逆向还原为外置 `.webp` 媒体文件）。
  3. **多 `<section class="slide">` 独立 `<h1>`**：运行态通过 `inert` 与 `hidden="until-found"` 隔离非激活页，任一时刻可访问性树仅暴露当前激活页唯一 `<h1>`。

## 3. 编译期四档光学字宽校准与防断行契约

- **四档中西混排标题字宽模型**：`build_standalone.py` 按汉字 `1.00`、宽体大写拉丁（`M/W/@/%/&`）`0.86`、常规大写字母 `0.76`、常规小写与数字 `0.56`、窄字符 `0.34` 乘以 `1.08` 跨平台安全余量估算 `.is-single-line` 宽度，自动注入默认（`4.75rem`）、`.is-title-md`（`4.05rem`）、`.is-title-lg`（`3.45rem`）或 `.is-title-xl`（`2.95rem`）。
- **数值与单位防断行保护**：编译期自动扫描常规 DOM 文本节点，将存在空格分隔的“数值/阶段词 + 单位/量词”（如 `31.5 %`、`1,280 万`、`40 ms`、`Stage 7`）包裹进 `<span class="nowrap">`，杜绝窄栏卡片内数字与单位跨行断裂。

## 4. 页面角色（`data-page-role`）与密度预算

| `data-page-role` | 适用页面类型 | 卡片框数上限 | 可见字数上限 | 标题门禁策略 |
| :--- | :--- | :---: | :---: | :--- |
| `cover` / `closing` | 首尾巨幕页 (`hero`) | — | `<=180` | `.is-single-line` 四档光学字宽校准；尾页禁“谢谢大家” |
| `section` | 篇章过渡页 (`section-divider`) | `<=3` | `<=220` | 左侧 `.c-sec-numeral` 序号 + 右侧核心破题拷问 |
| `breather` / `pivot` | 宣言 / 戏剧转折页 (`billboard` / `focus`) | `<=4` | `<=240` | 豁免长因果动词限制，支持 6–18 字短句与 `.c-hammer-mega` |
| `reveal` | 压轴揭幕页 (`reveal`) | `<=8` | `<=380` | 豁免长因果动词限制，启用聚光舞台与 `.c-reveal-kicker` |
| `content` | 常规战略分析 / 架构 / 实证页 | `<=8` | `<=380` | 强制 `20–36` 字麦肯锡因果判断标题（含驱动动词，禁短名词冒号） |
| `summary` | 模块化拍照总览墙 (`bento-summary`) | `<=14` | `<=460` | 高密度拼图豁免，浓缩全章/全篇核心亮点与量化结果 |

## 5. 强制四道质量门禁（4-Gate QA Loop）

```bash
# Gate 1: 占位符残留与文本完整性检查
python scripts/deck_text.py dist/deck.html --check-placeholders

# Gate 2 & Gate 3: MWG 1.0 静态门禁 + 双视角评分 + 真实 DOM 几何溢出探针 + 全页无遮挡截图
# （局部修改存量课件时追加 --baseline orig_deck.html 抑制未改动历史页既有告警；交付定稿启用 --strict）
python scripts/audit_deck.py dist/deck.html --dual-audit --strict --dom-probe --screenshots-dir intermediate/shots --slides all --report intermediate/qa.json
```

- **Gate 4（独立子代理对抗式视觉审查，强制执行）**：主 Agent 对自身代码存在确认偏误。只要环境生成了幻灯片截图（即使仅有 2–3 页），必须将截图路径交由未参与代码编写的独立子代理（或独立视觉复核步骤），以“假设必然存在排版缺陷”的对抗视角逐页排查溢出、页脚碰撞、留白失衡、标题高度漂移与装饰错位。当显式传入 `--dom-probe` 或 `--screenshots-dir` 而宿主机浏览器缺失/会话中断时，审计器按 `C-ERR-01` 直接返回非零退出码（严禁假阳性放行）。修复后仅重跑受影响页面直至达成 **`[QA PASS] | Errors: 0, Warnings: 0`、`[MWG 1.0 PASS: 8/8 Gates]`、`[DOM-PROBE: ON]` 零物理裁切且 `Overall >= 90/100`**。

## 6. 政企最后一公里：原生可编辑 `.pptx` 双栈桥接契约

当买方需要抽取页面并入内部 Office 汇报母版二次改字合稿时，使用 `scripts/export_pptx.py` 从同一份 `deck.spec.json`、解包工程目录或已编译的 `deck.html` 旁路导出原生 `.pptx`：

```bash
python scripts/export_pptx.py dist/deck.html -o dist/deck-editable.pptx
```

导出器默认采用 `dom` 模式（可通过 `--layout-mode template` 或 `--no-raster` 回退至 8 模板线框路径）：由本地 `package.json` 锁定的 `pptxgenjs` 构建演示文稿骨架，通过零依赖 CDP 在 `prefers-reduced-motion: reduce` 与同步主题/明暗覆写下采集 1920×1080 真实 DOM 几何坐标、自动展开 `[data-tabs]` 多页签、将内嵌 `<img>` 经离屏画布转为 PNG 并以 2 倍高清分辨率裁切 `<svg>`/`.svg-stage`/`.c-live-demo`；随后在 Python 进程内直调 `scripts/_ooxml_theme.py`（`apply_theme.js` 亦作为 Node 独立入口复用同一真源），在严格 Zip-Slip、XXE 拦截与 `<a:srgbClr>` 腐败扫描护栏下，将对齐 `assets/*.css` 的 12 槽位主题色、`<a:ea>` 中文字体槽位及 `slideMaster1.xml` `<p:clrMap>` 暗/亮极性写入 `.pptx`，实现真正支持母版合并与一键换肤的原生可编辑交付。
