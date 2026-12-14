# 运行时兼容性与证据边界

## 普通分析

- 本地分析需要 Python 3.11+、pandas 3.1.2；实时读取需要 Python 3.12+、garminconnect 0.3.22。以同一解释器的运行预检为准，不自动切换或安装。
- 预检分别返回包版本、模块定位结果和实际导入/API 符号探针。只有全部通过才返回 `RUNTIME_READY`；模块定位成功不称为可导入。
- 导入探针在同一解释器的短期子进程中运行，移除环境中的 GARTH/GARMIN 设置，不创建客户端、不恢复令牌、不请求健康数据。它不是网络沙盒，也不能替代真实服务可用性检查。
- 实时认证与洞察共用稳定的令牌快照检查和 Garmin 直连规则。洞察只做内存令牌恢复，不初始化账户 Profile/settings，也不持久化刷新后的令牌。SDK 和 HTTP 层重试均关闭；出现限流或传输失败后停止，不另造重试链。
- `insight_cn` 在解析参数后统一进入 bounded 实现；`--source local`、`--source=local`、省略本地默认来源及选项位于位置参数之前均沿同一入口。未显式授予健康读取或联网权限时仍失败关闭。上层显式 `--state-output` 仍沿既有最小状态写入器保存，不保存分析正文，默认拒绝覆盖；普通调用不新增任何写入。

## GarminDB 同步：独立的依赖一致组合

同步 runner 使用 `garmindb==4.0.1` 与其上游固定要求的 `garminconnect==0.3.11`；同步入口按该组合校验。实时读取和登录仍在本技能 `.venv` 使用 `garminconnect==0.3.22`，两套环境不得混装。

- 2026-10-10 的环境修复曾将 3.9.0 同步 runner 的 garminconnect 对齐为 0.3.11；2026-12-14 经用户明确授权重构后，另建独立虚拟环境 `C:/Users/shich/.gemini/venvs/personal-health-sync-401`（`garmindb==4.0.1` + `garminconnect==0.3.11` + `certifi==2026.11.20`），并将 `~/.GarminDb/HealthData/DBs/` 无损迁移至 GarminDB 4.0.1 分库布局（`sleep.db` + `hrv.db` / `hrv_status_summary` + `garmin.db` v15 + `garmin_monitoring.db` v8）。
- 实测核对 `garmindb_cli.py`（4.0.1）中 `GarminDbMain.__get_date_and_days` 的 AST 散列仍与代码绑定值 `0969e144a693559faae318a15a6d0b05493d9031e6a7c6b85a89fe5d35bf71ae` 一致，未发生日期逻辑漂移；本地读卡器、同步覆盖核验及指纹链优先读取 `sleep.db` 与 `hrv.db`，并在缺省时兼容既有 3.9.0 单库测试夹具。
- 只读兼容探针使用占位令牌和模拟传输，验证了真实 `Download` 构造、`display_name` 传递、不写入 profile 文件，以及首个 429/403 后刷新只发出一次请求即中止；未登录、未访问真实配置/令牌/健康库、未联网。回归入口为 `scripts/test_sync_runner_compatibility.py`，仅在显式指定 runner 解释器时运行。
- `pip check`、合成测试、导入探针和同步 dry-run 只能证明依赖与入口校验，不证明真实下载/导入成功。
- 修改 runner 后必须重新生成短期同步计划，旧计划的环境绑定失效；回退恢复点保留在 `C:/Users/shich/.gemini/venvs/personal-health-sync-390`、备份目录 `~/.GarminDb/HealthData/DBs-backup-390-20261214/` 及 `C:/Users/shich/MEMORY/.runtime-fixes/garmin-sync-20261010/`。
- 真实联网同步与窗口覆盖核验仍须处于明确授权范围内；不得借机读取无关健康历史、登录、改写令牌或下载轨迹。

## Pi 与 Codex 触发配置

- Pi 的发现及自动匹配以 `SKILL.md` 为准；本技能保留当前 Pi 自动匹配行为，显式设置 `disable-model-invocation: false`，不因格式维护改变用户调用方式。
- `agents/openai.yaml` 属于 Codex 配置，里面的 `allow_implicit_invocation: false` 不作为 Pi 权限控制。需要改变 Pi 为仅显式 `/skill:personal-health-analysis` 调用时，再按用户指定修改 frontmatter，不能假定另一运行时的策略已在 Pi 生效。
- 自动匹配只决定是否加载技能说明，不产生读取健康数据、联网、同步、保存或分享授权。
