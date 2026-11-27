# Headroom 产品需求规格说明书（PRD）

当前产品基线：**V0.1.2** · 形态：macOS 菜单栏原生内存守护应用（`Headroom.app`）+ AI Agent 可进化 Skill

**职责与维护边界：** 本文唯一维护当前已生效的产品定位、核心用户旅程、四项闭合内存对账口径、10 条内存滥用签名规则、三档自适应巡检策略及五重安全回收红线。视觉与 MenuBar Popover 交互契约详见 [DESIGN.md](DESIGN.md)；内核采样引擎、CLI 契约与双框架（NSH / MyGo）架构实现详见 [TECH.md](TECH.md)。

---

## 1. 产品定位与解决的核心痛点

在 AI Native 研发时代，开发者同时运行多个 AI Agent 宿主（ChatGPT/Codex、Claude Code CLI、Claude Desktop、Cursor、VS Code、Windsurf、Zed、BrowserOS），导致严重且隐蔽的内存膨胀：
1. **父子进程树归属黑盒**：macOS 活动监视器将 Agent 会话派生的本地开发服务器（Vite/Node/Python）、自动化测试（Playwright）和 stdio MCP 全部算在宿主应用名下，用户无法区分“宿主本体占用”与“会话遗留垃圾”。
2. **端口漂移与孤儿进程（Port-Drift & Ghosts）**：前序会话未关闭 `:8088`，后续会话自动顺延启动 `:8089`，或会话退出后子进程被 `launchd (PID 1)` 收养成为无主幽灵进程。
3. **多会话 N×M MCP 进程风暴**：全局启用的命令行（stdio）MCP 在每个新会话中重复拉起一套子进程且不随会话休眠回收。
4. **IDE 内部隐形膨胀**：混合工作区误唤醒 3GB 堆上限的 `tsserver / Volar` 编译器、未关闭的 Markdown Preview 累积十几个独立 Webview Renderer 进程，以及长周期运行导致的 Apple Silicon 统一内存 GPU 纹理膨胀。
5. **macOS 内存数字认知割裂**：系统面板显示的 `App Memory` 包含大量已释放但尚未清零的 `MADV_FREE_REUSABLE` 惰性页，导致面板总占用（如 58 GB）远大于所有进程 `Footprint` 实占之和（如 31 GB）。

**产品核心价值**：提供 **“400ms 内核级全景对账 + 10 条实战签名精准识别 + 五重护栏零误杀回收 + 历史累计节省激励账本 + 随排障经验持续进化”** 的 macOS 内存守护闭环。

---

## 2. 核心功能范围

| 核心域 | 现行产品能力范围 |
| --- | --- |
| **macOS MenuBar 常驻与快速感知** | 常驻 macOS 右上角状态栏（支持无 Dock 图标模式 `LSUIElement`），以动态圆环表达占用比例并配原生 `SF Pro` 等宽数字紧凑展示当前进程实占内存（如 `32.0G`）；点击状态栏图标在图标正下方弹出轻量控制面板，右键呼出快捷系统菜单。 |
| **四项 100% 闭合内存对账** | 消除活动监视器 / OpenActivity 的“神秘差额”，将系统表观已用内存拆解为 **① 全机进程实占 (`Sum of Footprints`) + ② 内核锁定与压缩 (`Wired + Compressed`) + ③ 已释放零延迟热备池 (`MADV_FREE Reusable Pool`) = 面板表观已用**，并同步展示 **④ 磁盘缓存与纯空白页** 及 **`memory_pressure` 无压力宽裕度 (%)**。 |
| **三档自适应检查策略** | 根据本机物理内存容量与实时 `memory_pressure` 自动切换 `RELAXED_PRECISION`（充裕精准）、`BALANCED_GOVERNANCE`（均衡治理）、`AGGRESSIVE_RESCUE`（高压施救）三档策略，动态调节闲置时长与 GPU 膨胀判定阈值。 |
| **10 条实战签名检测引擎** | 内置 `SIG-001 ~ SIG-010` 签名库（同目录多端口重复服务、超时静默开发栈、多会话重复 MCP、Playwright 测试残留、`PPID=1` 野生孤儿与环境变量 Ghost 血缘溯源、Electron GPU 统一内存膨胀、IDE Webview 预览进程堆积、混合工作区误唤醒重型 LSP、已删除工作目录 `Deleted CWD` 僵尸进程、`fseventsd` 系统泄漏看门狗）。 |
| **五重护栏程序化回收与配置治本** | 一键或按项发送 `SIGTERM` 优雅回收冗余进程并验证端口释放；支持跨 5 大 AI 工具（Codex / Claude Code / Cursor / Claude Desktop / Windsurf）审计并一键禁用高频膨胀的全局本地 stdio MCP。 |
| **持久化累计节省账本与激励看板** | 每次清理自动实测宿主前后 Footprint/RSS 差值，持久化追加至 `~/.mac-memory-guardian/history.json`，在 MenuBar App 与 Skill 中醒目展示 **累计夺回 GB 数、累计歼灭僵尸进程数、累计解救端口数与已解锁签名等级**。 |

---

## 3. 核心用户旅程契约（J01–J05）

| 旅程 ID | 触发场景与目标 | 成功结果与业务红线 |
| --- | --- | --- |
| **J01 状态栏一瞥与面板唤醒** | 用户在日常开发或运行多个 Agent 时查看右上角状态栏并点击图标 | 状态栏等宽数字清晰展示当前实占 GB；点击后 `<100ms` 展开面板，展示累计夺回战果、四项闭合对账、待优化项与 Top 进程树；按 `Esc` 或失焦自动收起。 |
| **J02 一键安全回收高置信冗余** | 面板检测到 `SIG-001 / SIG-003 / SIG-004 / SIG-006 / SIG-007 / SIG-009` 冗余项，用户点击「一键安全释放」 | 严格通过五重安全护栏，先校验 `(PID, comm)` 未发生复用再发送 `SIGTERM`；2 秒后自动复测内存差值、更新 `~/.mac-memory-guardian/history.json` 并刷新顶部累计夺回 GB 勋章；**严禁关闭用户主窗口或执行 `sudo purge`**。 |
| **J03 业务意图不确定项确认** | 检测到单实例静默开发服务 (`SIG-002`)、未注册孤儿进程 (`SIG-005`) 或混合工作区重型 LSP (`SIG-008`) | 明确标示 `UNCERTAIN_CONTEXT` 及项目目录/端口/运行时长，由用户单独确认后再清理，**严禁在无人值守下静默查杀单实例业务开发栈**。 |
| **J04 跨工具 MCP 膨胀治本** | 用户发现多会话重复派生 MCP 进程或查看 MCP 审计列表 | 清晰区分本地 `stdio` MCP 与零进程开销的远程 `HTTP/SSE` MCP；禁用操作将配置移入 `_disabled_mcpServers` 或设为 `enabled = false`，落盘前完成 JSON/TOML 语法强校验，原参数零丢失。 |
| **J05 新異常取证与签名蒸馏** | 遇到现有 10 条签名未覆盖的内存异常，通过 Agent Skill 完成深度取证 | 提取稳定特征写入 `engine/signatures.json` 并登记 `engine/case-ledger.md`，NSH 与 MyGo 两个桌面 App 无需重新编译即可直接加载新签名生效。 |

---

## 4. 统计口径与业务红线

1. **内存核心计量口径**：以 macOS 内核 `libproc` (`proc_pid_rusage` 的 `ri_phys_footprint`) 为主口径（与系统活动监视器 `Memory` 列一致），同时保留 `RSS` 作为对照（用于计算 `Footprint / RSS` 膨胀比值）。
2. **五重防误杀红线（代码级强制拦截）**：
   - 严禁触碰 `PID <= 1` 及 `/System/*`、`WindowServer`、`Finder`、`Dock` 等系统核心服务；
   - 严禁触碰当前调用链自身的祖先进程；
   - 严禁直接终止 `/Applications/*.app/Contents/MacOS/*` 根应用主进程（仅允许回收其下属异常子进程或可自愈的 `--type=gpu-process`）；
   - 严禁触碰 `~/Library/LaunchAgents` 与 `/Library/LaunchAgents` 已注册的受管常驻服务；
   - 严禁未经 `SIGTERM` 等待直接发送 `SIGKILL (-9)`。
