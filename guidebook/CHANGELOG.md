# Headroom 版本发布记录（CHANGELOG）

本文记录 Headroom 各正式版本的发布范围、核心架构演进与构建产物证据。现行生效的产品、设计与技术规范分别以 [PRD.md](PRD.md)、[DESIGN.md](DESIGN.md)、[TECH.md](TECH.md) 为准。

---

## V0.3.0 (2026-12-18) · headroom-0.3.0-arm64.dmg

- 新增六种界面主题，默认精密监控。通过「偏好设置 → 界面主题」切换液态玻璃、瑞士扁平、模拟仪表、新拟物或编辑式排版。升级保留原有外观和强调色。
- 每种主题共享首页建议列表、清理记录、Top 10 应用、AI 专项与实例确认。建议显示当前占用，实际释放量以复测为准。
- 新增本次面板会话近 10 分钟的实占趋势和峰值。至少两次有效采样后显示曲线，不增加后台轮询。

**安装**　适用于 Apple Silicon。退出旧版，打开 DMG 并将 Headroom.app 拖入 Applications。使用本地临时签名，未经 Apple 公证。

SHA-256 `1ff03eb1f043a43db390825440f588a315eac73daac6829c38b11454a814b9d6`

## V0.2.1 (2026-12-16) · headroom-0.2.1-arm64.dmg

- 新增丝带 H 应用图标。浅色为暖白底翡翠绿，深色为墨绿底薄荷绿。
- 在支持图标外观的 macOS 上，Finder 和安装窗口内的 Headroom.app 由系统选择图标。要跟随系统外观，请在“系统设置 → 外观”中把图标与小组件的样式设为自动。旧系统使用浅色图标。
- 应用内外观偏好仅控制面板。菜单栏保留实时内存圆环与 GB 读数。

打开 DMG，将 Headroom.app 拖入 Applications。已运行旧版时请先退出。采用本地临时签名，未经 Apple 公证。

SHA-256 `96bddca573948e53c50fdf44dda23e373a7345fb5d5346d4d3f74ecb42b5c971`

## V0.2.0 (2026-12-16) · headroom-0.2.0-arm64.dmg

- 首页新增四档仪表盘，显示已测进程实占占物理内存的比例。30% 归入轻松，60% 进入偏高，90% 进入极限。系统内存压力独立采集。
- 首页直达 Top 10 应用、AI 专项和单条建议。停止所选或全部实例前可在按钮旁核对范围，操作后复测并记录结果。
- 菜单栏统一显示 GB，优化图标、字体及深浅色显示。MCP 配置管理保留在 CLI。

**升级提示**　CLI 按规则命中仅返回待确认结果。使用自动化脚本时请检查 confirmation_required 状态。

**安装**　打开 DMG，将 Headroom.app 拖入 Applications。此包使用本地临时签名，未经 Apple 公证。原生窗口自动化验收尚未完成。

SHA-256 `07bf0d06cfadc9f35082ef0a9253cd5003dfac768f558dde5e4f3d671a3296f1`

## V0.1.2 (2026-11-27) — Appearance, Custom Accent Colors & Native MenuBar Polish

- **发布标签与归档**：Git Tag `V0.1.2` · Release Asset `headroom-0.1.2-arm64.dmg` (`2.8 MB`, SHA256: `960682e9829ab4d81fdf0717c4bd212ab9e0802f93dab00d24fd6642031489e5`)
- **核心交付范围**：
  1. **独立「偏好设置」子视图：外观三态切换与自定义强调色 (`app/main.go`, `app/web/index.html`)**：
     - 顶栏右侧与状态栏右键菜单新增「偏好设置」入口，在 `416 × 596 pt` 原生 `NSPopover` 内切换独立偏好子视图（支持一键恢复默认并附带实时四色闭合对账预览卡）；
     - **外观（Appearance）**：支持 `跟随系统 / 浅色 / 深色` 三段切换，底层联动 `mygo.Theme.SetSource` 与 `mygo.Theme.OnUpdated` 实时同步 AppKit 原生 `NSPopover` 毛玻璃材质（含顶部箭头）与前端光学变量；
     - **强调色（Accent Color）**：内置 7 枚精选预设（默认 `#10B981` 热带青柠绿、`#5E5CE6` 星云靛紫、`#3B82F6` 电光亮蓝、`#14B8A6` 深海翡翠青、`#F97316` 日落琥珀橙、`#EC4899` 极光玫粉、`#71717A` 钛金石墨灰）及 `+` 气泡内联全光谱色相条 / `#HEX` 输入框（防止调起系统色板窗口导致瞬态气泡失焦收起）；
     - **四色对账条防撞色让位**：左卡「① 实占」随强调色联动，当色相接近青、橙或蓝分段时，对应邻近段自动让位为青柠绿以保持四段高辨识度；配置原子持久化至 `~/.mac-memory-guardian/settings.json`。
  2. **MenuBar 状态栏瘦身与 macOS 原生细节打磨**：
     - 状态栏读数切回 macOS 原生 `SF Pro` 等宽数字体（`monospacedDigitSystemFont`），精简为紧凑的 **`圆环 + 实占 GB`（如 `32.0G`）**，横向宽度缩减逾 55%；
     - 一级与二级分段 Tab 统一采用原生桌面指针（`cursor: default`）；底栏左下角改为展示精确 **`上次采样 HH:MM:SS`** 时间戳，右下角新增内嵌自 `mygo.json` 单一事实源的 **`v0.1.2` 版本号** 并将按钮文案精简为 `退出`。
  3. **阶段零交互原型体系 (`prototypes/`)**：
     - 沉淀 `prototypes/_template.html` 母版规范与 `prototypes/appearance-accent-wireframe.html` 自包含交互线框对比稿。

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
