# Web Slide 项目构建、六大要素波浪审计与 MWG 1.0 质量门禁契约 (v3.1)

本契约定义 `scripts/build_standalone.py`、`scripts/svg_charts.py` 与 `scripts/audit_deck.py`（v3.1）的输入、双视角 × 六大发布会要素 × GoogleChrome/modern-web-guidance (MWG 1.0) 静态门禁闭环及最终交付验收标准。

## 1. 浏览器兼容基线（Baseline Target）与三大领域物理豁免

- **浏览器支持基线**：默认对齐 **`Baseline Widely Available`**（`color-scheme`、CSS `light-dark()`、原生 `<dialog popover="manual">`、`inert`、WebP Data URI），并以渐进增强方式接入 `document.startViewTransition()`、Top-Layer `@starting-style` / `transition-behavior: allow-discrete`、`hidden="until-found"`（`beforematch` 页内全文检索跳页）及 `focusgroup="tablist nomemory"`。
- **三大固定画布领域豁免（严禁套用通用流式文档规则破坏演示几何）**：
  1. **固定 `1920×1080` 逻辑画布与 `--deck-scale` 等比缩放**：豁免通用网页 `320px` 流式重排与禁固定高度规则，确保“全屏投影 = 16:9 鸟瞰缩略图 = `20in × 11.25in` 打印导出 PDF 页面”几何零漂移。
  2. **Standalone 单文件 WebP Base64 内联媒体**：`standalone` 模式豁免外置多文件 `<picture>` / `srcset`，统一由 `build_standalone.py` 压缩为 `image/webp` Data URI 保障单文件离线零依赖交付。
  3. **多 `<section class="slide">` 各自保留独立 `<h1>`**：运行态通过 `inert` 与 `hidden="until-found"` 隔离非当前幻灯片，任一演示时刻可访问性树中仅暴露当前激活页的唯一 `<h1>`。

## 2. 页面角色（`data-page-role`）与分角色双轨门禁契约

| `data-page-role` | 适用页面类型 | 卡片框数上限 | 可见字数上限 | 标题门禁策略 |
| :--- | :--- | :---: | :---: | :--- |
| `cover` / `closing` | 首尾殿堂巨幕页 (`hero`) | — | `<=180` | `.is-single-line` 三档光学字号自动校准；尾页严禁“谢谢大家” |
| `section` | 中间篇章过渡页 (`section-divider`) | `<=3` | `<=220` | 左侧 `.c-sec-numeral` 巨幅序号 + 右侧核心破题拷问 |
| `breather` / `pivot` | 3秒极简宣言 / 戏剧转折页 (`billboard` / `focus`) | `<=4` | `<=240` | **豁免长因果动词限制**，支持 6–18 字灵魂短句与 `.c-hammer-mega` |
| `reveal` | 压轴重磅揭幕页 (`reveal` · One More Thing) | `<=8` | `<=380` | **豁免长因果动词限制**，启用天光聚光舞台与 `.c-reveal-kicker` |
| `content` | 常规战略分析 / 架构解构 / 实证页 | `<=8` | `<=380` | 强制 `20–36` 字麦肯锡因果判断标题（含驱动动词，禁短名词冒号） |
| `summary` | 模块化拍照总览墙 (`bento-summary`) | **`<=14`** | **`<=460`** | 专属高密度拼图豁免，浓缩全章/全篇核心亮点与硬核参数供现场拍照传播 |

## 3. MWG 1.0 八大确定性静态审计规则（`audit_deck.py` 自动拦截）

1. **`MWG-HTML-01`**：`<head>` 必须声明 `<meta name="color-scheme" content="dark light">`。
2. **`MWG-UI-01`**：`#notes-drawer` 必须采用原生顶层 `<dialog id="notes-drawer" popover="manual">`。
3. **`MWG-A11Y-01`**：严禁在可聚焦元素（`<button>`、`<a href>`、表单控件或非负 `tabindex`）及其未声明 `inert`/`hidden` 的祖先节点上挂载 `aria-hidden="true"`。
4. **`MWG-A11Y-02`**：严禁使用正数 `tabindex`（如 `tabindex="1"`）破坏自然焦点顺序。
5. **`MWG-A11Y-03`**：所有 `<button>` 必须具备可见非隐藏文本或 `aria-label` / `aria-labelledby`（严禁仅靠 `title` 命名）；严禁在无 `role` 的普通 `<div>` / `<span>` 上滥用 `aria-label`。
6. **`MWG-A11Y-04`**：幻灯片内所有 `<img>` 必须显式声明 `alt` 属性（装饰图设为 `alt=""`）。
7. **`MWG-UI-02`**：`[data-tab-target]` 选项卡按钮不挂载冗余 `aria-controls`，且严禁在非 `tab`/`option` 角色元素上裸挂 `aria-selected`。
8. **`MWG-MOTION-01`**：包含 `@keyframes` 动画的样式必须具备 `@media (prefers-reduced-motion)` 保护。

## 4. 强制“初稿编译 ➔ v3.1 双视角 + MWG 1.0 审计 ➔ 手术精修 ➔ 定稿输出”闭环

```bash
python3 scripts/audit_deck.py intermediate/draft_v1.html --dual-audit --report intermediate/qa-v1.json
```

所有交付物必须同时达成 **`[QA PASS] | Errors: 0, Warnings: 0`、`[MWG 1.0 PASS: 8/8 Gates]` 且 `Overall >= 90/100`** 后方可呈现给用户。
