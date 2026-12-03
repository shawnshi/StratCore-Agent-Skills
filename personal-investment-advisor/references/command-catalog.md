# 命令目录（Command Catalog）

统一入口：`python -X utf8 scripts/pia.py <subcommand> [options]`。
运行前可通过 `--help` 查看精确参数。默认遵循免费公开数据源策略（[free-data-policy.md](free-data-policy.md)），所有输出包装为统一状态信封（`status_contract.py`）。暴露 `--decision-scope` 的命令默认采用 `advisory`，纯研究场景显式传 `research_only`。

---

## 一、 六大高层意图门面（首选日常入口）

1. **跨市场快速探针（`probe`）**
   ```powershell
   python -X utf8 scripts/pia.py probe --symbol <SYM> [--market US|CN|HK] [--asset-type stock|etf|fund] [--cik <CIK>] [--allow-foreign-issuer] [--cache-dir <dir>]
   ```
   - 自动校验证券代码语法与市场币种映射；美股普通股直连 Yahoo + Nasdaq + SEC EDGAR（含 `20-F/40-F/6-K` 外资发行人），A 股（沪深京 `/ B 股`）、港股与 ETF/基金返回实时/缓存快照。兼容旧写法 `pia.py research --symbol <SYM>`。
2. **个股投研数据包一键组装（`company-pack`）**
   ```powershell
   python -X utf8 scripts/pia.py company-pack --symbol <SYM> --as-of <YYYY-MM-DD> --task-dir <dir> [--market US|CN|HK] [--thesis-ledger <file>] [--guidance-ledger <file>]
   ```
   - 一次拉取并校验行情快照、SEC EDGAR 点时财务（含 `us-gaap`/`ifrs-full`、营收、CapEx、SBC 调整后自由现金流及年报期末对齐净资产）及已生效的 Thesis 条件与管理层指引兑现记录。
3. **看板双门校验与紧凑归档（`dashboard-commit`）**
   ```powershell
   python -X utf8 scripts/pia.py dashboard-commit <dashboard.json> --dashboard-root <dir> [--markdown-file <md>] [--compact-markdown] [--append-journal] [--journal-path <jsonl>] [--thesis-ledger <file> --conditions-file <cond.json> --confirmed-at <YYYY-MM-DD> --source-locator <uri>]
   ```
   - 串联 `dashboard_gate --strict-current-contract` $\rightarrow$ `dashboard_math_gate` $\rightarrow$ `save_dashboard` 原子归档；开启 `--compact-markdown` 或传入 `--markdown-file` 时通过 `<!-- pia-dashboard-json-sha256: ... -->` 哈希锚定，免除 `dashboard.md` 内重复拷贝整份 JSON 的上下文税。
4. **主动研究四阶段一键管线（`active-pipeline`）**
   ```powershell
   python -X utf8 scripts/pia.py active-pipeline --package <pkg.json> --promotion-policy <p1.json> --scan-policy <p2.json> --construction-policy <p3.json> --proposal-policy <p4.json> --task-dir <dir> [--force]
   ```
   - 在 `<task_dir>/active_pipeline/` 下串行产出 `01_validation.json`、`02_scan.json`、`03_construction.json` 与 `04_rebalance_proposal.json`，任一环节未达 `complete` 立即终止。
5. **持仓同步与个人配置护栏（`positions`）**
   ```powershell
   python -X utf8 scripts/pia.py positions --positions-file <positions.json> [--init] [--base-currency CNY|USD|HKD] [--csv <broker.csv>] [--cash-cny <n>] [--cash-usd <n>] [--cash-hkd <n>] [--remove <SYM...>] [--employer-sector <tag>] [--monthly-expense <n>]
   ```
   - 支持空仓初始化、中英文券商导出 CSV 对账、三币种现金更新，并自动核算发行人穿透集中度（单发行人 ≤ 30%、前三大 ≤ 65%）、应急现金跑道月数及雇主行业重叠度（≤ 15%）。
6. **统一复核、到期前瞻与校准（`review`）**
   ```powershell
   python -X utf8 scripts/pia.py review due [--thesis-ledger <file>] [--trigger-ledger <jsonl>] [--guidance-ledger <jsonl>] [--as-of <YYYY-MM-DD>] [--lookahead-days 14]
   python -X utf8 scripts/pia.py review calibrate [--journal-path <jsonl>] --output-path <report.md>
   python -X utf8 scripts/pia.py review pack --lane <numbers-auditor|evidence-auditor|contract-reviewer> --run-dir <run_dir> [--host antigravity|pi] [--out <brief.md>]
   ```

---

## 二、 Daily Sync 与日常运行编排

1. **一键日常同步（`daily-run`）**
   ```powershell
   python -X utf8 scripts/pia.py daily-run --positions-file <positions.json> --task-dir <run_dir> [--analysis-scope all|held_only] [--dashboard-root <dir>] [--risk-bounds-policy <file>] [--thesis-evidence-file <file> --conditions-file <file> --evidence-root <dir>] [--holiday-calendar-file references/market_holidays_2026_2027_multi.json] [--auto-risk-history] [--risk-return-horizon-days 5] [--skip-watchlist] [--reuse-artifacts] [--force] [--record] [--render-report]
   ```
   - 固定单一评估时点，内置单批次热驻留子进程池加速行情拉取，支持 Yahoo 主源及腾讯二级源（A 股、港股及 `USDCNY`/`HKDCNY` 汇率）无缝回退。
2. **一手披露证据采集（`collect-evidence`）**
   ```powershell
   python -X utf8 scripts/pia.py collect-evidence --task-dir <run_dir> --symbols <SYM...> --window-start <ISO> --window-end <ISO> [--scope-source <macro|sector|regulatory>=<url>@<published_at>] [--symbol-source <SYM>=<url>@<published_at>[@<tier>]]
   ```
3. **报告渲染与就绪汇总（`report` / `readiness` / `history`）**
   - 确定性报告渲染：`pia.py report --run-dir <run_dir> [--out <report.md>] [--expect-scope research_only|advisory|actionable]`
   - 可执行性就绪裁决：`pia.py readiness --run-dir <run_dir> [--out <rollup.json>]`
   - 跨运行索引与差分：`pia.py history {index,diff} --task-root <root> [--sections weights,boundaries,quotes]`

---

## 三、 原子级投研、风险与台账子命令（供精细编排或调试调用）

- **结构化 Brief 与财务投影流**：`pia.py research <brief.json>`、`pia.py edgar-fundamentals <SYM...> --as-of <YYYY-MM-DD>`、`pia.py screen --tickers <SYM...> --profile <name>`、`pia.py fact-prepare`、`pia.py fundamental-diagnostic`、`pia.py expectation-feedback`、`pia.py research-workflow`、`pia.py etf-packet`
- **事件/证伪条件回路**：`pia.py research-loop`、`pia.py isolated-research-loop [--allow-local-drives]`、`pia.py thesis-ledger {init,append,show,list,due}`（支持 `watch_entities` 产业链关联实体与 `next_catalyst_date`）
- **管理层指引与口径漂移台账**：`python -X utf8 scripts/management_claim_tracker.py <claims.json> [--append-ledger <guidance.jsonl>]` 或 `--ledger-summary <guidance.jsonl> [--stock <SYM>]`
- **主动研究单步入口**：`pia.py alpha-validate`、`pia.py alpha-scan`、`pia.py portfolio-construct`、`pia.py rebalance-proposal`。如需细粒度子进程逐步交接（与 `active-pipeline` 等价），可使用如下受检 Python 交接模板：

```python
import json
import subprocess
import sys
from pathlib import Path

PIA = Path(sys.argv[1]).resolve(strict=True)


def stage(arguments, output):
    completed = subprocess.run(
        [sys.executable, "-B", str(PIA), *arguments],
        capture_output=True, text=True, encoding="utf-8", check=False, timeout=300,
    )
    envelope = json.loads(completed.stdout)
    if (
        completed.returncode != 0
        or envelope.get("status") != "complete"
        or envelope.get("exit_code") != 0
        or envelope.get("route", {}).get("child_exit_code") != 0
        or not isinstance(envelope.get("result"), dict)
    ):
        raise RuntimeError(f"Stage stopped: {arguments[0]}: {envelope}")
    with Path(output).open("x", encoding="utf-8") as stream:
        json.dump(envelope["result"], stream, ensure_ascii=False, indent=2)


stage(["alpha-validate", "package.json", "--policy-file", "promotion.json"],
      "validation.json")
stage(["alpha-scan", "package.json", "--validation-report", "validation.json",
       "--policy-file", "scan-policy.json"], "scan.json")
stage(["portfolio-construct", "scan.json", "--policy-file", "construction-policy.json"],
      "construction.json")
stage(["rebalance-proposal", "construction.json", "--policy-file", "proposal-policy.json"],
      "proposal.json")
```
- **风险、压力测试与日历维护**：`pia.py risk-diagnostic --weights-file <w.json> --history <SYM=f.json>... [--fx-history <PAIR=f.json>] [--base-currency CNY] [--return-horizon-days 5]`、`pia.py scenario`、`pia.py dilution`、`pia.py calendar {build,closed,augment-cn-exchange}`、`pia.py validate {research-brief,dashboard,dashboard-math,history}`。
