<div align="center">

# Headroom

**Reclaim the memory your AI coding agents, IDEs, and background dev servers left running on macOS.**  
**为 AI 编程时代打造的 macOS 原生菜单栏内存全景对账与冗余治理工具**

[English](#english) · [简体中文](#简体中文) · [Download V0.1.2 DMG](https://github.com/meng8131/Headroom/releases/download/V0.1.2/headroom-0.1.2-arm64.dmg) · [Releases](https://github.com/meng8131/Headroom/releases)

</div>

---

<a id="english"></a>

## English

### Why Headroom?

In the AI-native development era, running multiple AI coding agents and IDEs side by side (`ChatGPT / OpenAI Codex`, `Claude Code CLI`, `Cursor`, `VS Code`, `Windsurf`, `BrowserOS`) creates massive, hidden memory bloat on macOS:

1. **Parent-Tree Attribution Blindness**: Activity Monitor attributes every agent-spawned dev server (`Vite`, `Next.js`, `Python`), test runner (`Playwright`), and `stdio` MCP process to the parent host app, making it impossible to tell host UI memory apart from forgotten background workloads.
2. **Port-Drift Zombies & Orphan Ghosts (`👻`)**: When port `:8088` is left open by a previous agent turn, the next turn silently spins up `:8089`. When a terminal or agent session exits, orphaned processes are reparented to `launchd (PID 1)`.
3. **Multi-Session `N × M` MCP Bloat**: Globally enabled `stdio` MCP servers spawn a separate process per conversation thread and rarely self-terminate.
4. **IDE Internal Creep**: Mixed workspaces wake up 3 GB `tsserver / Volar` language servers even when you only read Markdown, accumulate dozens of unclosed Webview Renderer processes, and bloat Apple Silicon unified GPU memory over multi-day uptime.
5. **The `MADV_FREE` Accounting Mystery**: macOS system monitors include lazy-freed `MADV_FREE_REUSABLE` pages in `App Memory`, creating a 15–25 GB gap between the top summary number and the sum of all running processes.

---

### Key Features

| Module | What It Does |
| --- | --- |
| **1. 100% Reconciled Memory Bar (`libproc` + `vm_stat`)** | Reads kernel `ri_phys_footprint` across 800+ processes in `<450ms` via `libSystem.B.dylib` (`proc_pid_rusage`) and reconciles the exact 4-part equation:<br>`① Process Footprints + ② MADV_FREE Reusable Pool + ③ Wired & Compressed = Reported Used` |
| **2. AI Special Governance (`AI 专项`)** | Organized into a cross-category summary and 3 drill-down views:<br>- **🤖 AI Hosts**: Splits **Host Core UI** vs. **Spawned Workload** with one-click **GPU Cache Reset** (1s seamless respawn without closing windows), **Webview Preview Cleanup**, and **Idle LSP Reclamation**.<br>- **⚡ Local Services & Sandboxes**: Lists agent-spawned dev stacks (with CWD & port-drift alerts), Playwright/CUA test sandboxes, and `PPID=1` Ghost processes (`👻`, traced via environment markers `CLAUDECODE`, `CODEX_HOME`, `CURSOR_TRACE_ID`, `VSCODE_PID` and `Deleted CWD` checks).<br>- **🔌 Cross-Tool MCP Switchboard**: Audits and toggles local `stdio` MCPs vs. zero-overhead remote `HTTP/SSE` MCPs across Codex, Claude Code, Cursor, Claude Desktop, and Windsurf. |
| **3. 5-Layer Safety Guardrails & Lifetime Ledger** | Programmatically blocks killing `PID <= 1`, macOS system services, registered `~/Library/LaunchAgents`, root `.app` windows, and the active caller chain. Verifies `(PID, args)` before sending `SIGTERM` and records net reclaimed GBs in `~/.mac-memory-guardian/history.json`. |
| **4. Native macOS MenuBar App (`<10 MB`)** | Built with [MyGo](https://mygo.run) (`Pure Go` + `WKWebView` + `NSPopover` Vibrancy). Supports **System / Light / Dark Appearance**, **7 Accent Presets + Custom Color Picker** (with 4-segment bar anti-collision harmonizer), and runs as a Dock-less menu bar accessory (`LSUIElement: true`) with a ~42 MB footprint. |

---

### Quick Start

#### Option 1: Download Prebuilt macOS App (Recommended)
1. Download [**`headroom-0.1.2-arm64.dmg`**](https://github.com/meng8131/Headroom/releases/download/V0.1.2/headroom-0.1.2-arm64.dmg) from [Releases](https://github.com/meng8131/Headroom/releases/tag/V0.1.2).
2. Open the DMG and drag **`Headroom.app`** into `/Applications`.

#### Option 2: Run CLI Inspector or Build from Source
```bash
# 1. Fast CLI inspection (<450ms via libproc)
python3 engine/inspect_memory.py --fast

# 2. Reclaim high-confidence bloat by signature IDs
python3 engine/inspect_memory.py --fast --reclaim-sigs SIG-001,SIG-004,SIG-006

# 3. Build Headroom.app and .dmg from source (requires Go 1.27+)
cd app
go run github.com/egoist/mygo/cmd/mygo@latest build -skip-build-command .
```

---

<a id="简体中文"></a>

## 简体中文

### 为什么需要 Headroom？

在 AI Native 研发时代，同时运行多个 AI 编程工具与 IDE（`ChatGPT / OpenAI Codex`、`Claude Code CLI`、`Cursor`、`VS Code`、`Windsurf`、`BrowserOS`）会导致隐蔽且严重的 macOS 内存膨胀：

1. **父子进程树归属黑盒**：macOS 活动监视器会将 Agent 会话拉起的本地开发服务（`Vite`、`Next.js`、`Python`）、自动化测试（`Playwright`）和 `stdio` MCP 子进程全部算在宿主应用名下，无法区分“宿主界面本体占用”与“会话遗留垃圾”。
2. **同目录端口漂移与断头幽灵进程 (`👻`)**：前序会话未关闭 `:8088`，后续会话自动顺延启动 `:8089`；当终端或 Agent 会话退出后，残留进程被 `launchd (PID 1)` 收养成为无主孤儿进程。
3. **多会话 `N × M` MCP 进程风暴**：全局开启的本地 `stdio` MCP 会在每个对话线程中重复派生一套子进程，且闲置后不自动回收。
4. **IDE 内部隐形膨胀**：混合工作区误唤醒 3 GB 堆上限的 `tsserver / Volar` 语言服务、未关闭的 Markdown 预览累积十几个独立 Webview 渲染进程，以及多日不重启导致的 Apple Silicon 统一内存 GPU 纹理缓存膨胀。
5. **macOS 内存面板的“神秘差额”**：系统监控面板中的 `App Memory` 包含了大量进程已释放但内核暂未清零的 `MADV_FREE_REUSABLE` 惰性页，导致面板总占用往往比所有进程实占之和多出 15~25 GB。

---

### 核心能力一览

| 核心模块 | 功能说明 |
| --- | --- |
| **1. 四项 100% 闭合内存对账 (`libproc` + `vm_stat`)** | 通过 `libSystem.B.dylib` (`proc_pid_rusage`) 在 `<450ms` 内直读全机 800+ 进程的内核级 `ri_phys_footprint`，实现与系统监控面板 100% 闭合的四项对账：<br>`① 进程真实占用 + ② 已释放零延迟热备池 (MADV_FREE) + ③ 内核锁定与压缩 = 面板表观已用` |
| **2. AI 专项治理 (`AI 专项`)** | 支持 **📊 跨类汇总** 与 **3 类独立明细钻取**：<br>- **🤖 宿主 App**：拆解 **宿主 UI 本体** vs **内部派生负载**，支持一键 **重置 GPU 缓存**（1 秒无感重建、不关窗口）、**回收独立 Webview 预览**、**回收闲置语言服务 (LSP)** 与 **清理派生沙盒**。<br>- **⚡ 本地服务 & 测试沙盒**：实时识别 AI 拉起的本地开发栈（含端口冲突告警）、Playwright/CUA 测试沙盒，以及通过环境变量指纹（`CLAUDECODE`、`CODEX_HOME`、`CURSOR_TRACE_ID`、`VSCODE_PID`）与消失目录检测（`Deleted CWD`）还原血缘的 `PPID=1` 幽灵进程 (`👻`)。<br>- **🔌 跨工具 MCP 总控台**：审计并一键切换 `OpenAI Codex`、`Claude Code`、`Cursor`、`Claude Desktop`、`Windsurf` 的本地 `stdio` MCP 启用/休眠状态并同步清理后台进程。 |
| **3. 五重防误杀护栏与累计节省账本** | 代码级强制保护 `PID <= 1`、macOS 系统核心进程、`~/Library/LaunchAgents` 常驻服务、桌面应用根主窗口及当前调用链自身；发送 `SIGTERM` 前二次核对进程启动参数防 PID 复用，并将每次实测净释放的内存记入 `~/.mac-memory-guardian/history.json` 累计激励账本。 |
| **4. 轻量原生 macOS MenuBar 应用 (`<10 MB`)** | 基于 [MyGo](https://mygo.run/zh)（`Pure Go` + `WKWebView` + 原生 `NSPopover` 毛玻璃）构建，支持 **跟随系统 / 浅色 / 深色外观切换** 与 **7 色预设 + 自定义强调色取色器**（内置四色条防撞色协调），`LSUIElement: true` 纯状态栏驻留不占 Dock，自身运行 Footprint 仅 ~42 MB。 |

---

### 快速开始

#### 方式 1：直接下载安装包（推荐）
1. 在 [Releases 页面](https://github.com/meng8131/Headroom/releases/tag/V0.1.2) 下载 [**`headroom-0.1.2-arm64.dmg`**](https://github.com/meng8131/Headroom/releases/download/V0.1.2/headroom-0.1.2-arm64.dmg)。
2. 双击挂载 DMG，将 **`Headroom.app`** 拖入 `/Applications` 即可使用（内置完整检测引擎，零外部目录依赖）。

#### 方式 2：命令行直接运行或源码编译
```bash
# 1. 极速全景扫描 (<450ms 内核采样)
python3 engine/inspect_memory.py --fast

# 2. 按命中签名 ID 安全回收并记入历史账本
python3 engine/inspect_memory.py --fast --reclaim-sigs SIG-001,SIG-004,SIG-006

# 3. 从源码编译生成 Headroom.app 与 .dmg (需 Go 1.27+)
cd app
go run github.com/egoist/mygo/cmd/mygo@latest build -skip-build-command .
```

---

### Built-in 10 Memory Abuse Signatures / 内置 10 条内存膨胀签名 (`engine/signatures.json`)

| ID | Signature Slug | 识别场景 (Description) |
| --- | --- | --- |
| `SIG-001` | `duplicate-dev-server-port-drift` | 同一项目目录下多端口重复启动的本地开发服务 (Port-Drift Zombies) |
| `SIG-002` | `agent-spawned-stale-dev-server` | 挂在 Agent 宿主或后台超时闲置的本地业务开发服务 |
| `SIG-003` | `multi-session-stdio-mcp-bloat` | 随多会话重复派生且未回收的本地 `stdio` MCP 进程群 |
| `SIG-004` | `orphan-automation-test-runner` | 自动化测试结束后残留的 Playwright / Headless 守护进程 |
| `SIG-005` | `launchd-adopted-orphan-dev-tool` | 原宿主退出后被 `launchd (PPID=1)` 收养的野生孤儿工具链进程树 |
| `SIG-006` | `electron-gpu-unified-memory-creep` | 长周期运行 Electron/Chromium 的 GPU 进程统一内存纹理膨胀 |
| `SIG-007` | `vscode-webview-renderer-accumulation` | IDE 内置 Markdown Preview / 插件 Webview 独立渲染进程堆积 |
| `SIG-008` | `idle-heavy-lsp-in-mixed-workspace` | 混合工作区误唤醒并长期闲置的重型语言服务器 (`tsserver / Volar / HTML`) |
| `SIG-009` | `deleted-cwd-zombie-process` | 工作目录或临时 `git worktree` 已从磁盘删除的僵尸进程 (`Deleted CWD`) |
| `SIG-010` | `fseventsd-system-memory-leak` | macOS 系统文件事件守护进程 (`fseventsd`) 内存泄漏看门狗 |

---

### Documentation / 规范文档

进入本仓库开展 AI 协同开发前，请先阅读 **[AGENTS_PROJECT.md](AGENTS_PROJECT.md)**（单一事实源路由、公开仓脱敏红线与验证门禁）。现行活文档集中维护于 **[guidebook/](guidebook/README.md)**：

- [Guidebook Index / 规范中心总览 (guidebook/README.md)](guidebook/README.md)
- [Product Requirements / 产品需求规格说明书 (guidebook/PRD.md)](guidebook/PRD.md)
- [Design Specification / 设计宪章与交互规范 (guidebook/DESIGN.md)](guidebook/DESIGN.md)
- [Stage-0 UI Prototype Template / 交互原型母版 (prototypes/_template.html)](prototypes/_template.html)
- [Technical Architecture / 技术架构与实现规范 (guidebook/TECH.md)](guidebook/TECH.md)
- [Changelog / 版本发布记录 (guidebook/CHANGELOG.md)](guidebook/CHANGELOG.md)
- [Case Ledger & Signature Evolution / 实战案例与签名进化台账 (engine/case-ledger.md)](engine/case-ledger.md)
