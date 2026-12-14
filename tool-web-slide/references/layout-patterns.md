# Layout Patterns (Keynote 六大要素舞台原型、MWG 无障碍交互与 Bento 拍照墙契约 v4.0)

`references/layouts.json` 是所有版式 ID 的唯一机器可读真源。v4.0 在 `1920x1080` 画布上完整融合了 **戏剧转折、3秒极简巨锤、端到端动态实战回放、Apple 标志性拍照级 Bento 总览墙、One More Thing 聚光揭幕舞台、无chrome全出血摄影舞台** 与 **MWG 1.0 原生无障碍语义契约**。

## 1. 首尾殿堂舞台单层双场背景骨架（`.keynote-bg-stage`）

v3.1 使用单一 `.keynote-bg-stage` 背景节点自动响应根级 `color-scheme` 与 `light-dark()` 令牌（同时向后兼容旧版 `.keynote-bg-dark` / `.keynote-bg-light` 双节点写法）：

```html
<section class="slide layout-hero" data-slide-id="cover-stage" data-layout="hero" data-page-role="cover" data-evidence="none" data-chapter="开篇" data-time="01:00" data-notes="【开场逐字稿】各位专家好，今天分享的核心命题是……">
  <div class="keynote-bg-layer keynote-bg-stage bg-preset-aurora"></div>
  <div class="keynote-bg-overlay"></div>
  <div class="relative z-10 flex-1 flex flex-col items-center justify-center text-center px-4">
    <div class="eyebrow-pill inline-flex items-center gap-2 px-4 py-1.5 rounded-full surface-elevated t-accent font-semibold mb-4">
      <span>KEYNOTE STRATEGY · 战略架构汇报</span>
    </div>
    <h1 class="stage-keynote-title is-single-line t-primary">从数字化医院迈向原生智能体协同医院</h1>
  </div>
  <footer class="relative z-10 shrink-0 flex items-center justify-between pt-2.5 border-t text-xs t-muted">
    <div class="t-secondary">战略咨询部</div>
    <span class="slide-num font-semibold tabular-nums t-secondary">01 / 12</span>
  </footer>
</section>
```

## 2. 三大旗舰发布会原型标准骨架

### 2.1 端到端真实演示播放器 (`.c-live-demo[data-live-demo]` · 按 `D` 键或点击按钮流式回放)

静止态与导出 PDF 时全部步骤默认 100% 清晰可见；点击右上角按钮或按键盘 **`D` 键**即刻触发带毫秒计时器的真实业务流逐帧回放（运行中再次点击可随时暂停恢复全流，遵循 WCAG 2.2.2）：

```html
<div class="c-live-demo flex-1" data-live-demo data-demo-interval="950">
  <div class="c-demo-toolbar">
    <span class="c-demo-title">INTERACTIVE WORKFLOW · 端到端临床链路实时回放</span>
    <div class="c-demo-controls">
      <span class="c-demo-clock" data-demo-clock>2.4s</span>
      <button type="button" class="c-demo-play-btn" data-demo-play>▶ 现场演示回放 (D)</button>
    </div>
  </div>
  <div class="c-demo-stage">
    <div class="c-demo-step" data-demo-step="1" data-demo-ms="0.4s">
      <div><span class="c-badge is-secondary mr-2">01 床旁拾音</span><span class="text-sm font-semibold t-primary">“患者术后第3天体温36.7℃，肺部听诊呼吸音清，今日拔除引流管”</span></div>
      <span class="text-xs font-mono t-accent">声纹降噪锁定主治医师</span>
    </div>
    <div class="c-demo-step" data-demo-step="2" data-demo-ms="1.1s">
      <div><span class="c-badge is-accent mr-2">02 病历落格</span><span class="text-sm font-semibold t-primary">自动结构化生成《日常病程记录》：生命体征 · 查体阳性/阴性体征 · 处置记录</span></div>
      <span class="text-xs font-mono t-accent">零键盘敲击自动映射</span>
    </div>
    <div class="c-demo-step" data-demo-step="3" data-demo-ms="1.8s">
      <div><span class="c-badge is-indigo mr-2">03 医嘱同步</span><span class="text-sm font-semibold t-primary">同步起草停引流管护理医嘱 + 换药医嘱草案，通过本体规则护栏一致性校验</span></div>
      <span class="text-xs font-mono t-indigo">零幻觉规则校验通过</span>
    </div>
    <div class="c-demo-step" data-demo-step="4" data-demo-ms="2.4s">
      <div><span class="c-badge is-accent mr-2">04 法定签章</span><span class="text-sm font-bold t-primary">主治医师床旁一键核对电子签名 ➔ 正式落库 HIS / EMR 核心记录系统</span></div>
      <span class="c-kpi-badge">书写耗时 -60% ✓</span>
    </div>
  </div>
</div>
```

### 2.2 MWG 无障碍多视角选项卡 (`[data-tabs]` · 支持方向键切换、页内 `Ctrl+F` 自动跳页与 PDF 克隆展开)

编写 `[data-tabs]` 时严禁添加冗余 `aria-controls`；`slide-engine.js` 会自动补齐 `role="tablist"`、`focusgroup="tablist nomemory"`、`role="tab"`、`role="tabpanel"`、`hidden="until-found"` 与 `beforematch` 监听，并用 `::after` 实线底边框呈现非纯色激活指示器：

```html
<div class="flex-1 flex flex-col gap-4 min-h-0" data-tabs data-print-expand="all">
  <div class="c-tab-list" role="tablist" aria-label="决策角色价值视角">
    <button type="button" class="c-tab-btn is-active" data-tab-target="dean">院长视角 · 国考与质量</button>
    <button type="button" class="c-tab-btn" data-tab-target="cio">信息主任 · 架构与演进</button>
  </div>
  <div class="c-tab-panel is-active" data-tab-panel="dean">
    <div class="c-compare-pair">
      <div class="c-pitch-bad">传统被动迎检话术……</div>
      <div class="c-pitch-good">事中实时风控拉升四级手术与 CMI 指标……</div>
    </div>
  </div>
  <div class="c-tab-panel" data-tab-panel="cio">
    <div class="c-compare-pair">
      <div class="c-pitch-bad">推倒重来式大包替换风险……</div>
      <div class="c-pitch-good">存量底座解耦共生与智能体平滑挂载……</div>
    </div>
  </div>
</div>
```

### 2.3 Apple 标志性模块化拍照总览墙 (`layout-bento-summary` + `data-page-role="summary"`)

专用于大章节收尾或全篇实战战果总览（`audit_deck.py` 自动豁免至 `<=14` 个拼图格与 `<=460` 字）：

```html
<section class="slide layout-bento-summary" data-slide-id="bento-overview" data-layout="bento-summary" data-page-role="summary" data-evidence="required" data-chapter="实战全景总览" data-time="01:00" data-notes="【现场逐字稿】这一屏浓缩了核心深水区运行的全部硬核指标。">
  <header class="shrink-0">
    <div class="eyebrow-rule"><span>TAKE-PHOTO SUMMARY · 全场景实战成果一图总览</span></div>
    <h1 class="t-primary">走出实验室穿透百五十家大型医院核心现场，一屏定格规模化临床实证</h1>
  </header>
  <div class="canvas-card layout-bento-summary flex-1 min-h-0">
    <div class="c-bento-grid">
      <div class="bento-cell is-hero bento-4x2">
        <span class="text-xs font-mono font-semibold t-accent">SCALE · 规模化生产落地</span>
        <div class="c-hammer-mega">150+</div>
        <div class="text-base font-bold t-primary">大型二三级医院核心深水区常态运行</div>
      </div>
      <div class="bento-cell bento-4x1">...</div>
      <div class="bento-cell bento-4x1">...</div>
      <div class="bento-cell bento-4x1">...</div>
      <div class="bento-cell bento-4x1">...</div>
    </div>
  </div>
</section>
```

### 2.4 聚光揭幕舞台 (`layout-reveal` + `data-page-role="reveal"`)

专用于重磅新产品/新架构发布，顶部自带天光锥形聚光束与 `.c-reveal-kicker` 徽章：

```html
<section class="slide layout-reveal" data-slide-id="encore-reveal" data-layout="reveal" data-page-role="reveal" data-evidence="none" data-chapter="架构发布" data-time="02:00" data-notes="【现场逐字稿】下面揭晓下一代原生智能核心系统方案。">
  <header class="shrink-0">
    <div class="c-reveal-kicker"><i data-lucide="sparkles" class="ico-sm"></i><span>KEYNOTE REVEAL · 核心架构发布</span></div>
    <h1 class="t-primary">正式揭晓下一代原生智能核心系统架构</h1>
  </header>
  <div class="canvas-card layout-reveal flex-1 min-h-0">...</div>
</section>
```

## 3. 具象化数字视觉锤与 `1x vs Nx` 倍率碾压组件 (`.c-hammer-mega` + `.c-multiplier-bar`)

```html
<div class="c-multiplier-bar">
  <div class="mult-row is-baseline">
    <div class="mult-meta"><span class="t-muted">传统手工多系统翻阅基线 (1x)</span><span class="font-mono t-muted">15.0 min</span></div>
    <div class="mult-track"><div class="mult-fill" style="--pct: 20%;"></div></div>
  </div>
  <div class="mult-row is-hero">
    <div class="mult-meta"><span class="font-semibold t-primary">意图驱动秒级重组 (5x 提速)</span><span class="font-mono font-bold t-accent">3.0 min (-80%)</span></div>
    <div class="mult-track"><div class="mult-fill" style="--pct: 100%;"></div></div>
  </div>
</div>
```

## 4. 演讲者可控渐进揭示 (`data-step`) 与跨页 Magic Move (`data-morph-id`)

- **分步揭示 (`data-step="1..N"`)**：挂载于卡片或 SVG `<g data-step="2">` 上。舞台模式按 `→` / `Space` 优先推进当前页待揭示步骤；PDF 打印、总览视图及 `prefers-reduced-motion: reduce` 自动全量展开。
- **跨页 Magic Move (`data-morph-id`)**：在连续两页的锚点要素上挂载相同 `data-morph-id="hero-metric"`，翻页时自动绑定原生 `view-transition-name` 实现无缝位移缩放（每页同 ID 仅生效首个可见元素）。

## 5. 零页框满出血舞台 (`full-bleed-media` / `split-photo-bleed` / `blackout-statement`) 与留存稿假设条

- `full-bleed-media`：使用 `.bleed-media-layer` + `.bleed-scrim-bottom` + `.bleed-caption-panel`，免除标准页眉与页脚。
- `split-photo-bleed`：左侧 `.split-bleed-visual` 满出血实景图，右侧 `.split-bleed-copy` 无框文字与指标。
- `leave-behind` 异步决策留存稿：可在页脚上方嵌入 `<div class="c-assumption-strip">` 注明口径边界，并在 `.source-note` 上标注 `data-source-tier="primary|audited|estimate|illustrative"`。
