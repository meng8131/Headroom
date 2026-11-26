# Headroom 版本发布记录（CHANGELOG）

本文记录 Headroom 各正式版本的发布范围、核心架构演进与构建产物证据。现行生效的产品、设计与技术规范分别以 [PRD.md](PRD.md)、[DESIGN.md](DESIGN.md)、[TECH.md](TECH.md) 为准。

---

## V0.1.0 (2026-11-26) — Initial Public Release

- **发布标签与归档**：Git Tag `V0.1.0` · Release Asset `headroom-0.1.0-arm64.dmg` (`2.83 MB`)
- **核心交付范围**：
  1. **内核级极速采样与四项 100% 闭合内存对账 (`engine/inspect_memory.py`)**：
     - 基于 `libSystem.B.dylib` (`proc_pid_rusage`) 实现 `<450ms` 全机进程 `ri_phys_footprint` 采样；
     - 结合 `vm_stat` 拆解 `① 进程真实占用 + ② 已释放零延迟热备池 (MADV_FREE) + ③ 内核锁定与压缩 = 面板表观已用`，消除系统监控面板的差额困惑。
  2. **内置 10 条 Agent 时代内存膨胀签名 (`engine/signatures.json`)**：
     - 覆盖同目录多端口漂移 (`SIG-001`)、超时静默开发服务 (`SIG-002`)、多会话重复 `stdio` MCP (`SIG-003`)、残留 Playwright 测试器 (`SIG-004`)、`PPID=1` 野生孤儿与环境变量血缘溯源 (`SIG-005`)、Electron/Chromium GPU 统一内存膨胀 (`SIG-006`)、IDE 独立 Webview 预览堆积 (`SIG-007`)、混合工作区误唤醒重型 LSP (`SIG-008`)、已删除目录 `Deleted CWD` 僵尸进程 (`SIG-009`) 与 `fseventsd` 系统泄漏看门狗 (`SIG-010`)。
  3. **五重程序化安全护栏与持久化累计账本**：
     - 强制保护系统核心服务、`LaunchAgents` 常驻服务、桌面应用根主窗口及当前调用链；发送 `SIGTERM` 前校验 `args` 前缀防 PID 复用，并将净释放内存写入 `~/.mac-memory-guardian/history.json`。
  4. **Apple macOS HIG 原生 `NSPopover` MenuBar 应用 (`app/`)**：
     - 基于 MyGo `NewFlyout({ Tray, Popover: true })` 构建无 Dock 图标（`LSUIElement: true`）原生菜单栏气泡应用；
     - 支持 2x Retina 动态圆环仪表状态栏图标、`#03 热带青柠` 主题、原生透明毛玻璃 + 微暗透光内嵌槽、`Top 应用` 行内展开 Top 5 子进程抽屉，以及 `AI 专项`（跨类汇总 / 宿主 App / 本地服务 / MCP 开关）分级治理。
