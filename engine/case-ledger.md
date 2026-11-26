# Headroom — 实战案例与签名进化台账 (Case Ledger)

本文件记录排查 macOS 内存异常后沉淀的典型案例及其转化为 `signatures.json` 规则的依据。

---

## CASE-01：`ChatGPT.app` 显示占用 4.51 GB 内存（实为 Codex 桌面端 + 派生开发栈与 24 个重复 MCP）

- **表象**：macOS 活动监视器显示 `ChatGPT` 占用 4.51 GB（RSS 合计 7.20 GB，共 59 个子进程），底下出现大量 `Codex (Aperitif)`、`node`、`Python`。
- **根因拆解**：
  1. **应用包身份归并**：`/Applications/ChatGPT.app` 的 `CFBundleIdentifier` 为 `com.openai.codex`，活动监视器按父子进程树将其派生的所有开发与工具子进程全部算在 `ChatGPT` 名下。
  2. **同目录双端口重复 Vite（Port-Drift）**：`codex app-server` 下同时挂着两套 `~/Projects/acme-web/frontend` 的 Vite 服务（`:8088` 占 412 MB Footprint，`:8089` 占 620 MB Footprint），外加一套 `api-backend` Python 服务（`:10010` 占 239 MB）。仅这三套闲置近 4 小时的开发服务就占了 **1.31 GB**。
  3. **多会话 stdio MCP 8 倍膨胀**：`~/.codex/config.toml` 全局启用了 3 个命令行 (`stdio`) MCP，每个会话独立拉起一套且未回收，累积 **8 套 × 3 = 24 个进程**（~220 MB Footprint / 550 MB RSS）。
- **处置结果**：
  - `SIGTERM` 清理残留前后端进程 + 24 个冗余 MCP 进程；
  - 在 `~/.codex/config.toml` 将低频 `stdio` MCP 设为 `enabled = false`；
  - `ChatGPT` 内存从 **4.51 GB 降至 2.28 GB（-49.4%）**，子进程从 59 个降至 28 个。
- **沉淀规则**：`SIG-001` (`duplicate-dev-server-port-drift`)、`SIG-002` (`agent-spawned-stale-dev-server`)、`SIG-003` (`multi-session-stdio-mcp-bloat`)。

---

## CASE-02：VS Code 残留 Playwright Test-Server、双端口孤儿实例与 `LaunchAgents` 白名单区分

- **表象**：全机扫描发现 VS Code 下残留的测试服务，以及多个 `PPID=1` 的后台 Node/Python 进程。
- **根因拆解**：
  1. VS Code 插件进程下残留 `@playwright/test/cli.js test-server`（已闲置 22 小时，94 MB Footprint / 125 MB RSS；另一项目已闲置 4 小时，73 MB Footprint / 112 MB RSS）。
  2. `~/Projects/mobile-web-app` 下存在两套脱离父进程的 `node scripts/local/start.mjs`（监听 `:53993` 与 `:53991`，运行近 2 天，合计 92 MB Footprint / 178 MB RSS），同时命中 `SIG-001` 与 `SIG-005`。
  3. **关键反例与规则进化**：`PPID=1` 下的 `supervisord` 与本地受管守护进程实为 `~/Library/LaunchAgents/*.plist` 注册的开机自启服务。若仅凭 `PPID=1` + `node/python` 会造成误报。
- **处置结果**：`SIGTERM` 清理 2 个残留 Playwright test-server 与 2 个野生孤儿进程，释放 259 MB Footprint / 415 MB RSS，监听端口全部回收。
- **沉淀规则**：`SIG-004` (`orphan-automation-test-runner`)、`SIG-005` (`launchd-adopted-orphan-dev-tool`)，并在 `inspect_memory.py` 中新增 **`load_registered_launch_agents()` 自动白名单识别** 与 **跨签名 PID 优先级去重**。

---

## CASE-03：长周期运行的 VS Code GPU 进程在 Apple Silicon 统一内存下膨胀至 1.95 GB Footprint

- **表象**：透视连续运行 5 天的 VS Code（总 Footprint 6.0 GB），发现单个 `Code Helper --type=gpu-process` 的 RSS 仅 243.1 MB，但 Footprint 高达 **1,945.0 MB**（Footprint/RSS 比值达 8.0x）。
- **根因拆解**：在 macOS Apple Silicon 统一内存架构下，长期不重启的 Electron/Chromium 应用会在 `--type=gpu-process` 中累积大量未回收的 Metal 纹理与 IOSurface 显存缓存。
- **处置结果**：对该 GPU 进程发送 `SIGTERM`，VS Code 在 1 秒内无感重建新 GPU 进程，Footprint 从 **1,945.0 MB 降至 796.0 MB（单进程立省 1,149 MB）**，所有已打开窗口与编辑状态无损。
- **沉淀规则**：`SIG-006` (`electron-gpu-unified-memory-creep`)。

---

## CASE-04：“仅用于看 Markdown”的 VS Code 占用 4.65 GB（混合工作区误唤醒 Vue/TS 编译器 + 15 个 Webview 预览进程堆积）

- **表象**：用户仅使用 VS Code 阅读 Markdown 文档，但 VS Code 仍占用 4.65~4.80 GB Footprint（7.9 GB RSS，38 个子进程）。
- **根因拆解**：
  1. **混合工作区误唤醒重型 LSP**：VS Code 工作区同时挂载了代码总目录与前端代码库，导致后台自动常驻了 2 套 3GB 堆上限的 `tsserver.js + vue.volar`、`typingsInstaller` 与 2 套 `htmlServerMain`（共 5 个进程，闲置 19 小时，占 733 MB Footprint）。
  2. **独立 Webview 预览沙箱堆积**：18 个 `Code Helper (Renderer)` 中仅 3 个带 `--vscode-window-config` 主窗口标志，其余 15 个全是不带该标志的独立 Webview 渲染进程（占 699 MB Footprint / 2,088.1 MB RSS）。
- **处置结果**：对 15 个闲置 Webview Renderer 与 5 个闲置重型 LSP 发送 `SIGTERM`，VS Code Footprint 进一步降至 **1,823.8 MB（较初始 5,993 MB 累计下降 -69.6%）**。
- **沉淀规则**：`SIG-007` (`vscode-webview-renderer-accumulation`)、`SIG-008` (`idle-heavy-lsp-in-mixed-workspace`)。

---

## 新增规则蒸馏规范（Distillation Protocol）

当遇到未命中 `signatures.json` 的高内存或异常派生进程时，完成排查后按以下步骤沉淀：

1. **提取稳定特征**：优先使用 `cwd` + `监听端口模式` + `父进程特征` + `命令行关键字` + `闲置时长/CPU 阈值` 的组合，避免硬编码特定 PID 或个人路径。
2. **区分治标与治本**：
   - 治标（Runtime Action）：明确推荐信号（默认 `SIGTERM`）及后置校验（进程消失、端口释放）。
   - 治本（Config Root Cause）：若由 Agent/IDE 配置文件引起，记录配置文件路径与开关字段。
3. **同步更新**：向 `engine/signatures.json` 追加新 `SIG-XXX` 条目，并在本文件追加简要 Case 记录。
