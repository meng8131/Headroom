# Headroom 设计宪章与交互规范（DESIGN）

版本：**V0.1.0** · 适用：macOS MenuBar 原生应用（`Headroom.app`）与可视化战报卡片  
设计基准：参考 Apple 官方 [《Human Interface Guidelines — 针对 macOS 设计》](https://developer.apple.com/cn/design/human-interface-guidelines/designing-for-macos)

---

## 1. 设计理念：原生 `NSPopover` 通透呼吸感 × 复利激励反馈

Headroom 遵循 Apple macOS HIG 的三大原则（**层次 Hierarchy、融合 Harmony、克制 Deference**）：
1. **原生 `NSPopover` 直透毛玻璃（Zero Milky Fog）**：根画布保持 `100% transparent`，直接透出 macOS AppKit `NSPopover` 的原生高斯模糊背景；绝不在根画布或列表外围叠加泛白/死灰的不透明遮罩。
2. **微暗内嵌透光槽（Inset Translucent Well）**：仅顶部双主指标卡使用微暗透光内嵌槽（深色模式 `rgba(0, 0, 0, 0.22)` + `1px solid rgba(255, 255, 255, 0.10)` 细亮边；浅色模式 `rgba(255, 255, 255, 0.52)`），既保留 80%+ 的毛玻璃透光感，又将纯白/深黑字体衬托得刀刻般锐利。
3. **无框悬浮列表与悬停显露操作（Hover-Reveal Actions）**：下半区应用列表直接悬浮在原生 `NSPopover` 毛玻璃上，无外围大框、无行间冗余分割线；操作按钮平时隐藏保持严格等高对齐，鼠标悬停或展开时平滑浮现。

---

## 2. 空间架构：动态圆环 MenuBar 状态栏 + `NSPopover` 气泡窗

### 2.1 状态栏 2x Retina 动态圆环仪表（`trayGaugeIcon`）
- **动态圆环绘制**：在 Go 端每次采样后实时绘制 `32×32 px`（`16×16 pt @2x`）抗锯齿圆环仪表盘（底轨 `30% Alpha`，当前实占弧度 `100% Alpha` 自 12 点钟方向顺时针填充，中心配芯片圆点），设为 `IconIsTemplate: true` 自动适配深浅色状态栏。
- **等宽内联读数（`MonospacedTitle`）**：使用 Figure Space (`\u2007`) 对齐等宽数字（如 `29.9G` 或 `29.9G·省1.5G`），防止数字跳动引起状态栏图标位移。

### 2.2 `NSPopover` 气泡窗口（`416 × 596 pt`）五段式垂直布局

| 分区层级 | 视觉结构与核心信息 | 交互契约 |
| --- | --- | --- |
| **Zone 1：极简控制中心顶栏** | 左侧绿色呼吸灯 + `Headroom` + `XX% 余量`；右侧 `24×24 pt` 圆形 SF Symbol 旋转刷新按钮 | 点击刷新时图标执行线性旋转动画，不设笨重的网页式外框 |
| **Zone 2：双内嵌透光主卡**<br>*(Dual Inset Wells)* | - **左卡（全景闭合对账）**：`XX.XX GB` 大字（320ms 三次方阻尼滚动动效）+ 四色圆角分段比例条 + `实占 / 热备 / 内核 / 缓存` 2×2 图例<br>- **右卡（累计夺回余量）**：`XX.XX GB` 碧海青大字 + 清理进程数 / 释放端口数 / `fseventsd` 状态 | 实时反映内存对账与 `~/.mac-memory-guardian/history.json` 累计复利战果 |
| **Zone 3：上下文状态横幅** | 洁净态显示单行轻量勾号提示；发现膨胀项时切换为暖橙提示条并附带 **`[一键释放]`** 主按钮 | 点击后按钮变为 `释放中...`，2 秒复验完成后展示净释放 MB 回执 |
| **Zone 4：原生滑块分段器**<br>*(NSSegmentedControl)* | 一级双栏：**`Top 应用`** vs **`AI 专项`**（带 `--seg-well-bg` 凹槽与悬浮滑块） | `AI 专项` 内提供 **SF Symbols 线性图标二级切换栏**（`汇总 / 宿主 / 服务 / MCP`，禁用彩色 Emoji） |
| **Zone 5：无框直透列表区** | - **`Top 应用`**：展示真实应用图标、名称、进度条与 GB 读数；**点击任意应用原地展开 Top 5 子进程抽屉（Inline Accordion）**，支持单点回收可重建子进程<br>- **`AI 专项`**：支持跨类汇总卡片跳转、`宿主` 悬停显露瘦身按钮、`服务` 单项停止、`MCP` 一键休眠并清理 | 底部配 `1px` 细分割线与圆角 `退出 Headroom` 按钮 |

---

## 3. `#03 热带青柠 (Tropical Lime & Aqua)` 语义色标与光学参数

| 语义角色 | 深色模式 (Dark NSPopover) | 浅色模式 (Light NSPopover) | 适用元素 |
| --- | --- | --- | --- |
| **`html, body` 根画布** | `transparent` (100% 直透原生 `NSPopover`) | `transparent` (100% 直透原生 `NSPopover`) | 整个气泡窗口底板 |
| **`--well-bg` (顶部内嵌卡)** | `rgba(0, 0, 0, 0.22)` | `rgba(255, 255, 255, 0.52)` | 顶部双主卡与状态横幅 |
| **`--well-border` (内嵌卡细边)** | `rgba(255, 255, 255, 0.10)` | `rgba(0, 0, 0, 0.08)` | `1px` 光学高光/内凹边界 |
| **`--text-primary`** | `rgba(255, 255, 255, 0.95)` | `#111827` | 核心标题、主数值、应用名称 |
| **`--text-secondary`** | `rgba(255, 255, 255, 0.68)` | `rgba(17, 24, 39, 0.68)` | 卡片副标题、图例标签、右侧辅助读数 |
| **`--text-tertiary`** | `rgba(255, 255, 255, 0.50)` | `rgba(17, 24, 39, 0.50)` | 进程数、RSS、底部耗时说明 |
| **`--c-app` (主品牌 / 实占)** | `#10B981` $\rightarrow$ `#84CC16` (热带青柠绿渐变) | `#10B981` $\rightarrow$ `#84CC16` | ① 进程实占分段、应用占比进度条、呼吸灯 |
| **`--c-pool` (复利 / 热备池)** | `#22D3EE` (碧海亮青) | `#06B6D4` (碧海青) | ② 热备复用池、累计夺回 GB 大字 |
| **`--c-wired` (内核 / 派生负载)** | `#FB923C` (阳光暖橙) | `#F97316` (阳光橙) | ③ 内核锁定分段、AI 宿主派生负载、告警按钮 |
| **`--c-cache` (文件缓存)** | `#60A5FA` (晴空蓝) | `#3B82F6` (电光蓝) | ④ 磁盘文件缓存分段 |
