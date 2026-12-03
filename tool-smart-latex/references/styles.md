---
title: Style References
date: 2026-11-25
status: Active
author: System
---

# Style References

Presets for the Smart LaTeX engine. Every typographic number below was measured
from a compiled PDF before it was written down (TeX Live 2026, Pandoc 3.14,
Windows CTeX fonts); re-measure `\the\baselineskip`, `\the\linewidth` and the
actual body font in the task copy before claiming compliance.

## Typography contract takes precedence

Read the skill's `SKILL.md` typography procedure and the current `WRITING.md`
before selecting a style. A bundled preset is a starting point. It is not a publisher-approved exception,
and only explicit user instructions or an applicable
supplied template or publisher, journal, legal, or brand guide override
conflicting defaults; retain the other requirements.

For ordinary English body text, check 10–12 pt, an actual baseline distance of
120–145% of the font size, and a target of 45–90 characters per line. Use left
alignment unless an explicit governing style requires justification; enable the
appropriate language's hyphenation when justification is required.

For Chinese paginated body text (`WRITING.md` v1.7.0), check 10.5–11 pt (zihao 5
at 10.54 pt up to 10.95 pt), an actual baseline distance of 160–175% of the font
size (150% floor for high-density reports), 34–42 Chinese characters per line in
single-column layouts, and 18–24 Chinese characters per line in two-column
layouts. Apply Chinese spacing and punctuation to Chinese passages; do not
reinterpret the English character-count target as a Chinese character limit.

The 15–20 px (`0.9375rem–1.25rem` / `1rem–1.125rem`) screen defaults are not PDF
point-size settings.

## Language routing

The templates take one switch, `cjk`, which `smart_engine.py` passes as
`-M cjk=true|false` after reading the source (extracting `word/document.xml` for
`.docx` archives, or honoring `--lang`). It selects the CTeX `scheme` and
therefore changes four things at once:

| | `cjk=true` (Chinese) | `cjk=false` (English) |
| :--- | :--- | :--- |
| CTeX `scheme` | `chinese` | `plain` |
| Heading, caption and box labels | Chinese | English |
| Body size & leading | 10.54–10.95 pt, 161.5–163.2% leading | 10.00–10.95 pt, 120.0–124.2% leading |
| Body alignment | justified (LaTeX default) | ragged right (`ragged2e`) |

The switch follows the dominant language: Chinese is chosen when ideographs make
up at least 20% of the ideograph-plus-letter count. A genuinely mixed document
cannot have two leading values at once, so `--linespread` overrides the routed
default when a governing style requires one value throughout. Code is stripped
before the language is counted, so an English document quoting a few Chinese
characters stays English.

## Measured presets

Measured on English (`cjk=false`, ragged right) and Chinese (`cjk=true`,
justified) documents built from the bundled templates:

| Style code | Class and options | EN size / baseline (leading) | ZH size / baseline (leading) | Measure | English chars/line | Chinese chars/line |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **`academic`** | `ctexart` two-column, A4 | 10.00 pt / 12.00 pt (120.0%) | 10.54 pt / 17.20 pt (163.2%) | 236.2 pt (8.3 cm/col) | 56 | 22 |
| **`book`** | `ctexbook`, 11 pt, A4 | 10.95 pt / 13.60 pt (124.2%) | 10.95 pt / 17.68 pt (161.5%) | 438.2 pt (15.4 cm) | 87 | 40 |
| **`tech_book`** | `ctexbook`, 11 pt, A4 | 10.95 pt / 13.60 pt (124.2%) | 10.95 pt / 17.68 pt (161.5%) | 441.0 pt (15.5 cm) | 88 | 40 |
| **`tech_report`** | `ctexart`, 11 pt, A4 | 10.95 pt / 13.60 pt (124.2%) | 10.95 pt / 17.68 pt (161.5%) | 438.2 pt (15.4 cm) | 87 | 40 |
| **`cv`** | `article` + `ctex`, 11 pt, A4 | 10.95 pt / 13.60 pt (124.2%) | 10.95 pt / 17.68 pt (161.5%) | 438.2 pt (15.4 cm) | 87 | 40 |

All five presets satisfy both the English targets (10–12 pt, 120–145% actual
baseline leading, 45–90 chars/line) and the Chinese targets (10.5–11 pt,
160–175% actual baseline leading, 34–42 single-column / 18–24 two-column Chinese
chars/line).

## Pandoc compatibility

Each template carries the subset of Pandoc's own LaTeX prelude these presets
need, because a custom `--template` replaces Pandoc's default template entirely:

* `\tightlist`, and `\passthrough` (required as soon as `--listings` is used);
* `\newcounter{none}` guarded by `\@ifundefined{c@none}`, without which every
  table fails with `No counter 'none' defined`;
* the `secnumdepth` branch, so `--number-sections` actually controls numbering;
* `\pandocbounded`, which Pandoc ≥ 3 wraps around every image;
* `\pandocfootnotemark` and `\pandocfootnotetext`, emitted by Pandoc ≥ 3.14 for
  deferred footnotes inside tables, captions, and definition lists;
* `newunicodechar` mappings for `≈`, `≤`, `≥`, `±`, `×`, and `→` so inline
  Unicode math operators do not vanish silently in fonts lacking those glyphs;
* the `CSLReferences` environment and citation commands used by `--citeproc`.

## Filters

* **`scripts/twocol_table.lua`** (`academic` only): rewrites Pandoc's
  `longtable` output into `tabularx` (inside a `table[htbp]` float when captioned,
  or centered inline when uncaptioned) because `longtable` is not supported in
  two-column mode. Honors proportional `colspecs` widths as scaled `\hsize`
  columns and translates `col_span` / `row_span` cells into `\multicolumn` and
  aligned placeholders. Limitation: a `tabularx` block cannot break across
  pages, so a table taller than one column overflows with an overfull warning
  instead of continuing on the next page. For a long table in a two-column
  document, place it manually in a `table*` float or use a single-column preset.
* **`scripts/div_boxes.lua`**: recursively maps fenced divs (including nested
  divs) onto the tcolorbox environments a style actually defines, so a div whose
  class is not in the map renders as plain content instead of an undefined
  environment:

  | Style | Div classes | Environment |
  | :--- | :--- | :--- |
  | `book` | `definition`, `theorem`, `alert`, `note`, `tip` | `definitionBox`, `theoremBox`, `alertBox` |
  | `tech_book` | `note`, `tip` | `techNote` |
  | `tech_report` | `code`, `tip`, `note` | `codeBox`, `tipBox` |

## Citations

`--bibliography` (and optionally `--csl`, both resolved to absolute paths before
Pandoc switches into the output directory) switches on `--citeproc`; with no flag
the engine uses the single `.bib` file found next to the source and warns when
several are present. Without either, Pandoc leaves `[@key]` in the text as-is:
the citation keys are preserved but no reference list is produced. When
`--citeproc` is not active and `cjk=true`, the `academic` template loads
`gbt7714` for a hand-written `\bibliography{...}`; `--citeproc` and `gbt7714`
are mutually exclusive alternatives, and a GB/T 7714 numeric reference list via
Pandoc needs a matching CSL file passed with `--csl`.

## Style detection

With `--style auto` the engine scores the first 3000 characters (lowercased,
extracted from XML for `.docx`) for English word-boundary hits and Chinese
structural keyword hits:

| Style | English Keywords | Chinese Keywords |
| :--- | :--- | :--- |
| **Academic** | abstract, introduction, reference, conclusion, method, doi, figure, table | 摘要, 关键词, 引言, 研究方法, 实验结果, 结论, 参考文献, 基金项目 |
| **CV** | education, experience, skills, project, resume, curriculum vitae, contact, email | 个人简历, 教育背景, 教育经历, 工作经历, 项目经历, 专业技能, 联系方式, 求职意向 |
| **Tech Report** | code, python, java, function, api, install, usage, guide, tutorial | 接口, 部署, 安装, 配置, 架构, 调用, 示例, 指南, 技术报告 |
| **Book** | chapter, prologue, once upon a time, dialogue, story | 第一章, 第二章, 序言, 前言, 楔子, 尾声 |
| **Tech Book** | o'reilly, technical, programming, software, hardware | 实战, 编程指南, 源码剖析, 深入理解, 权威指南, 技术手册 |

Text-like sources containing fenced code blocks get +5 for `tech_report` and
`tech_book`. Ties are resolved in the fixed priority `academic`, `cv`,
`tech_report`, `tech_book`, `book`; a score of zero across all styles falls back
to `tech_report`, so short technical notes with code blocks stay in `tech_report`
unless book-specific keywords raise `tech_book` higher. Pass `--style`
explicitly when detection matters.

## Style-specific features

* **Tech Report**: `listings` syntax highlighting with `extendedchars=false` so
  UTF-8 CJK comments render cleanly under XeLaTeX; shell escape stays disabled.
  Inline code becomes `\lstinline` wrapped in `\passthrough`.
* **Book / Tech Book**: custom tcolorbox environments reachable from Markdown
  through the div classes listed above; `tech_book` uses a low-glare editorial
  title page supporting an optional `subtitle` metadata field without hardcoded
  English series slogans.
* **Academic**: two-column layout (`8.3 cm` per column, `0.8 cm` gutter) with a
  single-column abstract and conditional `gbt7714` support.
* **CV**: `fontawesome5` icons and `paracol` for a split layout (opt-in via
  LaTeX blocks), with `hyperref` loaded last for clean PDF bookmarks. Page
  numbers stay on because CVs frequently span two or more pages.
