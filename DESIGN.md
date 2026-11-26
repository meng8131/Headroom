# Headroom 设计宪章与交互规范（DESIGN）

版本：**V0.1.0** · 适用：macOS MenuBar 原生应用（`Headroom.app`）与可视化战报卡片

---

## 1. 设计理念：把“冰冷的进程表”变成“有复利激励的守护仪表盘”

传统系统监控工具（Activity Monitor / Stats / CleanMyMac）罗列上百个孤立的进程名与 PID，既看不出“谁是谁拉起的”，清理完也没有正向成就感。Mac Memory Guardian 的界面遵循三大原则：
1. **激励先行（Hero Achievement First）**：首屏顶部永远展示**“已累计为你夺回 XX.XX GB 内存 · 歼灭 XX 个僵尸进程 · 守护等级 Lv.X”**，让每次点开都获得正向反馈。
2. **账面 100% 闭合（Zero-Mystery Accounting）**：将“进程实占、内核锁定、已释放热备池、缓存与空白”四项同屏对账，彻底消除用户对 macOS `MADV_FREE` 伪占用的焦虑。
3. **上下文可解释（Context over PID）**：每条待优化项必须说人话——展示**所属宿主、项目目录 (`cwd`)、监听端口、静默时长、幽灵血缘 (`Ghost 👻`)** 与**为什么可以安全回收**。

---

## 2. 空间架构：MenuBar 状态栏 + 轻量弹出面板（Popover / Panel）

### 2.1 状态栏图标与实时读数（MenuBar Status Item）
- **图标规范**：采用 16×16 pt（32×32 px @2x）单色镂空 Template 内存芯片/守护盾图标，由 macOS 自动适配浅色/深色壁纸文字着色。
- **状态栏内联标题（Monospaced Title）**：
  - 使用等宽数字字体（Tabular / Monospaced Numerals），避免数字跳动引发状态栏图标位移。
  - **洁净态**：显示当前全机进程实占，如 `28.6 GB`；
  - **发现可回收项态**：追加醒目可省提示，如 `28.6G · 可省 1.5G`。
- **双键交互契约**：
  - **左键点击（Primary Click）**：在状态栏图标正下方居中弹出（或收起）主守护面板；
  - **右键点击（Secondary / Ctrl+Click）**：弹出原生 `NSMenu` 快捷菜单（立即扫描、一键清理高置信冗余、切换显示窗口、退出守护）。

### 2.2 弹出面板（Popover Panel）四段式垂直布局
面板默认尺寸：`440 × 600 pt`（紧凑、无需水平滚动，支持键盘 `Esc` / `Cmd+W` 隐藏至状态栏）：

| 分区层级 | 视觉结构与核心信息 | 交互动作 |
| --- | --- | --- |
| **Zone 1：顶部激励勋章栏**<br>*(Lifetime Achievement Banner)* | 四宫格高对比数字卡：<br>① **累计夺回 (`6.44 GB`)**<br>② **累计清进程 (`56 个`)**<br>③ **解救端口 (`7 个`)**<br>④ **签名库 (`Lv.1 · 10 条`)** | 右上角提供「立即刷新扫描 (`440ms`)」按钮与当前策略档位徽章（如 `🟢 充裕精准模式`）。 |
| **Zone 2：四项闭合内存对账卡**<br>*(100% Reconciled Memory Bar)* | 并列展示：<br>- **进程实占** (`28.7 GB`)<br>- **已释放热备池** (`21.1 GB · 零延迟复用`)<br>- **内核锁定+压缩** (`8.7 GB`)<br>- **内核无压力宽裕度** (`93% Normal`) + `fseventsd` 状态 | 让用户一眼对上系统面板的 ~58 GB，理解那 ~21 GB 是随时可用的热备池。 |
| **Zone 3：命中签名待优化区**<br>*(Actionable Findings)* | - **有命中项时**：列出每条命中签名的标题、置信度标签（`HIGH` / `UNCERTAIN`）、Footprint MB、项目路径/端口，顶部提供主行动按钮 **「一键安全释放 (预计 XX MB)」**，单项提供独立「回收」按钮；<br>- **0 命中项时**：显示绿色健康状态卡 *“当前全机 100% 洁净，未发现冗余开发栈、残留测试或膨胀 MCP”*。 | 点击回收后按钮进入 `清理复验中 (2s)...` 状态，完成后自动刷新差值并累加至顶部夺回勋章。 |
| **Zone 4：Top 进程树 & MCP 生态**<br>*(Top Host Trees & Ecosystem)* | 展示 Top 8 根进程树（显示**真实引擎身份**如 `ChatGPT -> OpenAI Codex Desktop`、Footprint MB、RSS MB、子进程数、运行时长）及 5 大工具 MCP 膨胀风险概览。 | 支持快速识别当前哪个宿主占用了最多内存。 |

---

## 3. macOS 27 Liquid Glass 视觉与色彩规范（Design Tokens）

遵循 macOS 27 `NSGlassEffectView` / `NSGlassEffectContainerView` 光学材质标准，采用 **冷光冰晶色系（Luminous Ice, Mint & Pearl）**，全面摒弃传统的死板 1px 实线边框与高饱和霓虹撞色：

| 材质 / 语义角色 | 参数与色值规范 | 适用元素 |
| --- | --- | --- |
| **窗口级原生液态玻璃** | `Panel: true`, `Frameless: true`, `Transparent: true`, `Vibrancy: mygo.VibrancyGlass`, `CornerRadius: 22` | 根悬浮面板（透出桌面壁纸与背后窗口光影） |
| **卡片级折射玻璃 (`glass.Glass`)** | `Material(glass.Glass{Clarity: 0.40})`（折射率 1.5 超椭圆边缘弯曲 + 顶部高光细边，无阴影无死板描边） | 顶部导航胶囊、双主指标卡、状态胶囊、进程列表行 |
| **液态融合分段器 (`glass.Group`)** | `glass.NewGroup(c)` (`Radius: 15, Merge: 22`) | 「Top 宿主进程树 / AI 工具 MCP 审计」切换器（相邻玻璃面板边缘呈液态弯月面融合） |
| **滚动边缘渐隐 (`glass.ScrollEdge`)** | `Material(glass.ScrollEdge{})` | 进程列表滚动视口顶部边缘 |
| **交互膨胀玻璃 (`Interactive: true`)** | `glass.Glass{Interactive: true}` | 刷新按钮、一键释放按钮、列表行（悬停点亮高光边缘，按压时轻微光学膨胀） |
| **`--c-app` (主品牌色 / 进程实占)** | `#10B981` $\rightarrow$ `#84CC16` (热带青柠绿渐变) | ① 进程实占分段、进程内存占比条、主图标与选中胶囊 |
| **`--c-pool` (正向复利 / 热备复用)** | `#06B6D4` (碧海青 Lagoon Aqua) | ② 热备复用池、累计夺回 GB 大字、充裕度徽章 |
| **`--c-wired` (内核锁定 / 派生负载)** | `#F97316` (阳光暖橙 Sunny Orange) | ③ 内核锁定+压缩分段、AI 宿主派生负载、待优化提醒 |
| **`--c-cache` (磁盘文件缓存)** | `#3B82F6` (电光晴空蓝 Electric Blue) | ④ 磁盘文件缓存分段 |
| **`--bg-canvas` / `--glass-card`** | 纯净中性底板 (`#F5F6F8` / `#FFFFFF`；深色 `#12141A` / `#1C2028`) | 移除背景板杂色光斑，保持色彩聚焦于核心指标与进度条 |
