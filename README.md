<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="app/brand/HeadroomDark.png">
  <img src="app/brand/Headroom.png" width="112" alt="Headroom">
</picture>

# Headroom

**Keep your Mac ready for what matters most.**<br>
**为 AI 编程时代打造的 macOS 原生菜单栏内存全景对账与冗余治理工具**

[English](#english) · [简体中文](#简体中文) · [Download V0.3.0 DMG](https://github.com/meng8131/Headroom/releases/download/V0.3.0/headroom-0.3.0-arm64.dmg) · [Releases](https://github.com/meng8131/Headroom/releases)

</div>

[Feature Pool](guidebook/FEATURE_POOL.md)

> [V0.3.0](guidebook/CHANGELOG.md) · Apple Silicon · Ad hoc signed, not notarized. CLI signature matches require confirmation.
> Apple Silicon 安装包采用本地临时签名，未经 Apple 公证。CLI 按规则命中仅返回待确认状态，MCP 配置管理保留在 CLI。



---

<a id="english"></a>

## English

### Why Headroom?

In the AI-native development era, running multiple AI coding agents and IDEs side by side (`ChatGPT / OpenAI Codex`, `Claude Code CLI`, `Cursor`, `VS Code`, `Windsurf`, `BrowserOS`) creates massive, hidden memory bloat on macOS:

1. **Parent-Tree Attribution Blindness**: Activity Monitor attributes every agent-spawned dev server (`Vite`, `Next.js`, `Python`), test runner (`Playwright`), and `stdio` MCP process to the parent host app, making it impossible to tell host UI memory apart from forgotten background workloads.
2. **Port-Drift Zombies & Orphan Ghosts (`👻`)**: When port `:8088` is left open by a previous agent turn, the next turn silently spins up `:8089`. When a terminal or agent session exits, orphaned processes are reparented to `launchd (PID 1)`.
3. **Multi-Session `N × M` MCP Bloat**: Globally enabled `stdio` MCP servers spawn a separate process per conversation thread and rarely self-terminate.
4. **IDE Internal Creep**: Mixed workspaces wake up 3 GB `tsserver / Volar` language servers even when you only read Markdown, accumulate dozens of unclosed Webview Renderer processes, and bloat Apple Silicon unified GPU memory over multi-day uptime.
5. **Memory accounting**: The gap between system estimates and process footprints can have multiple causes. Headroom labels the residual as unattributed.
---

### Key Features

Open **Settings → Interface Theme** to choose Precision Monitor (default), Liquid Glass, Swiss Flat, Analog Meter, Soft UI or Editorial. The same recommendations, instance review and cleanup history are available in every theme. Existing appearance and accent preferences carry over.

The ten-minute chart uses successful samples from this panel session. Refresh to collect another sample. No background polling is added. [Preview with sample data](prototypes/themes.html) by opening the file in a local checkout.

| Module | What It Does |
| --- | --- |
| Process memory | The four usage levels compare measured process footprints with physical RAM. System pressure is tracked separately. |
| Top 10 apps and AI | Open either list from the dashboard. Their shares use measured process memory and can overlap. |
| Recommendations | Review individual instances and confirm the scope before stopping. The history distinguishes process size from measured net change. |
| Menu bar | See memory in GB and customize appearance and accent colors. |

---

On supported Macs, the app icon follows the system icon style. The in-app appearance setting controls the panel only.

### Quick Start

#### Option 1: Download Prebuilt macOS App (Recommended)
1. Download [**`headroom-0.3.0-arm64.dmg`**](https://github.com/meng8131/Headroom/releases/download/V0.3.0/headroom-0.3.0-arm64.dmg) from [Releases](https://github.com/meng8131/Headroom/releases/tag/V0.3.0).
2. Open the DMG and drag **`Headroom.app`** into `/Applications`.

#### Option 2: Run CLI Inspector or Build from Source
```bash
# 1. Fast CLI inspection
python3 engine/inspect_memory.py --fast

# 2. Preview only. A signature match does not authorize termination.
python3 engine/inspect_memory.py --fast --dry-run --reclaim-sigs SIG-001,SIG-004,SIG-006

# 3. Build Headroom.app and .dmg from source (requires Go 1.27+)
cd app
go run github.com/egoist/mygo/cmd/mygo@v0.10.0 build -skip-build-command .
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
5. **内存差额**：系统估算值与进程实占之间的差额有多种来源，未归因部分不能直接视为可回收内存。

---

支持图标外观的 macOS 会根据系统图标样式选择丝带 H 的浅色或深色版本。应用偏好设置仅控制面板外观。

### 核心能力一览

打开 **偏好设置 → 界面主题**，可选精密监控（默认）、液态玻璃、瑞士扁平、模拟仪表、新拟物和编辑式排版。切换主题保留建议列表、实例确认和清理记录。升级沿用已有外观与强调色。

近 10 分钟趋势使用本次面板会话的有效采样。至少两次采样后显示曲线，可点击重新采样。没有新增后台轮询。下载源码后可在浏览器打开[主题交互原型](prototypes/themes.html)体验模拟数据。

| 核心模块 | 功能说明 |
| --- | --- |
| 进程实占 | 按已测进程实占与物理内存的比例分档。系统内存压力独立采集。 |
| Top 10 应用与 AI 专项 | 首页直达，两者均以已测进程实占为分母，范围可能重叠。 |
| 建议与记录 | 查看每个实例，在按钮旁确认停止范围。记录区分进程原占用与复测净变化。 |
| 菜单栏 | 以 GB 显示实占，支持外观和强调色设置。 |

---

### 快速开始

#### 方式 1：直接下载安装包（推荐）
1. 在 [Releases 页面](https://github.com/meng8131/Headroom/releases/tag/V0.3.0) 下载 [**`headroom-0.3.0-arm64.dmg`**](https://github.com/meng8131/Headroom/releases/download/V0.3.0/headroom-0.3.0-arm64.dmg)。
2. 双击挂载 DMG，将 **`Headroom.app`** 拖入 `/Applications` 即可使用（内置完整检测引擎，零外部目录依赖）。

#### 方式 2：命令行直接运行或源码编译
```bash
# 1. 极速全景扫描
python3 engine/inspect_memory.py --fast

# 2. 仅预览匹配对象，命中规则不代表已确认停止实例
python3 engine/inspect_memory.py --fast --dry-run --reclaim-sigs SIG-001,SIG-004,SIG-006

# 3. 从源码编译生成 Headroom.app 与 .dmg (需 Go 1.27+)
cd app
go run github.com/egoist/mygo/cmd/mygo@v0.10.0 build -skip-build-command .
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
