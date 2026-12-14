# 绑定项目设计系统 (v3.1 MWG `light-dark()` 兼容规范)

仅在用户提供品牌规范、现有演示或明确要求继承既有视觉系统时读取本文件。项目级设计系统是基础主题之上的可选覆盖层，不替代技能内的主题注册表。

## 唯一接入方式

1. 把经过筛选的项目级 token 和组件覆盖写入自定义 CSS 文件（如 `src/design-system.css`）。
2. 通过 `scripts/build_standalone.py` 的 `--design-css` 参数（或在 `deck.config.json` 中声明 `"designSystem": {"stylesheet": "src/design-system.css"}`）在基础主题之后注入覆盖层：

```bash
python scripts/build_standalone.py \
  --slides-html slides.html \
  --title "项目汇报" \
  --theme swiss \
  --design-css src/design-system.css \
  --out dist/deck.html
```

- `standalone` 模式：自动将 `design-system.css` 内联在主题样式表之后；
- `bundle` 模式：自动复制至 `dist/assets/design-system.css` 并按序引用。

## 提取与双主题 `light-dark()` 兼容规则

- 优先使用 CSS Color 5 `light-dark(亮场色值, 暗场色值)` 在 `:root[data-theme="..."], body[data-theme="..."]` 上一次性定义双场自适应语义变量，自动跟随根级 `color-scheme` 与键盘 `T` 键切换；若同步修改内置主题色槽，须保持与单一真源 `references/theme-tokens.json` 一致并通过 `python scripts/sync_tokens.py --check` 零漂移校验。
- 品牌字体仅引用本地合法文件或系统安全回退栈，严禁引入外部 `@import` 或公网 CDN。

## 最小示例

```css
:root[data-theme="swiss"],
body[data-theme="swiss"] {
  --accent: light-dark(#0043ce, #38bdf8);
  --accent-secondary: light-dark(#1d4ed8, #818cf8);
}
```

构建完成后，运行 `python scripts/audit_deck.py dist/deck.html --dual-audit` 执行结构、双视角与 MWG 1.0 门禁校验。
