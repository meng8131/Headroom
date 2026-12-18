# Headroom 技术架构与实现规范（TECH）

本文维护 Headroom 的核心检测/回收引擎架构、JSON IPC 数据契约，以及基于 **MyGo (`mygo.run`)** 构建的 macOS MenuBar 原生应用 `Headroom.app` 实现方案。产品范围与安全红线见 [PRD.md](PRD.md)，视觉与交互规范见 [DESIGN.md](DESIGN.md)。

---

## 1. 仓库目录拓扑与单一事实源

```text
headroom/                            ← 仓库根 & 日常启动目录
├── README.md                        中英双语产品概览、快速开始与规范入口
├── AGENTS_PROJECT.md                项目 AI 治理总纲：SSoT 路由、零 PII 脱敏红线、五重安全护栏与验证命令
├── guidebook/                       【唯一现行活文档中心（原位更新）】
│   ├── README.md                    标准文档矩阵与任务短阅读路径
│   ├── PRD.md                       功能范围、四项闭合内存对账口径、10条签名与五重安全红线
│   ├── DESIGN.md                    六套面板主题与交互契约
│   ├── TECH.md                      技术架构与契约文档（本文）
│   └── CHANGELOG.md                 版本发布范围与构建产物记录
├── engine/                          【唯一权威核心引擎（随包嵌入 Contents/Resources/engine/）】
│   ├── inspect_memory.py            libproc 内核采样 + 10条签名引擎 + 5重安全护栏回收 + 账本持久化 CLI
│   ├── signatures.json              机器可读签名库
│   └── case-ledger.md               脱敏实战案例与签名蒸馏台账
├── app/                             【Headroom 原生 macOS MenuBar App 源码】
│   ├── mygo.json                    MyGo 打包配置（LSUIElement: true，内置 ../engine 资源）
│   ├── go.mod                       Go 模块定义（module headroom，依赖 github.com/egoist/mygo）
│   ├── main.go                      Go 后端绑定服务 + AppKit NewTray 动态圆环图标 + NewFlyout NSPopover
│   ├── main_test.go                 前端资源内嵌与构建校验单测
│   └── web/                         设置、首页、主题样式与趋势图
└── work/                            【本地隔离区，.gitignore 忽略】调色工作台、测试账本与临时产物
```

---

## 2. 核心引擎技术原理（`engine/inspect_memory.py`）

1. **内核级 `libproc` 极速采样（`<450ms`）**：
   - 通过 `ctypes.CDLL("/usr/lib/libSystem.B.dylib")` 直接调用 Darwin 内核 `proc_pid_rusage(pid, RUSAGE_INFO_V4, &info)`，以微秒级延迟读取用户态进程的字节级 `ri_phys_footprint`。
2. **四项 100% 闭合内存对账算法**：
   - 解析 `vm_stat`（Page Size = `16384` Bytes）：
     - `App Memory (Reported) = Anonymous pages - Pages purgeable`
     - `Reported Used = App Memory + Pages wired down + Pages occupied by compressor`
     - `MADV_FREE Reusable Pool = max(0, Reported Used - Sum(All Process Footprints) - Wired - Compressed)`
3. **进程树 Top 5 子进程角色分解与五维 AI 生态遥测**：
   - `summarize_top_trees()` 为每个根应用树提取 `top_children`（自动标注 `App 主进程`、`GPU 纹理渲染进程`、`独立 Webview 预览`、`LSP 语言服务`、`CUA/Node REPL 沙盒` 及是否支持安全单独回收 `reclaimable`）；
   - `build_ai_ecosystem_telemetry()` 生成五维 AI 研发遥测（`spawned_dev_services`、`test_and_sandbox_runners`、`orphan_ghost_processes`、`active_ai_hosts`、`mcp_config_audit`）。
4. **程序化安全回收与自动记账事务（`execute_programmatic_reclaim`）**：
   - 执行 5 重代码级护栏校验 $\rightarrow$ 拍摄所属根宿主 `before_host_footprint_mb` 快照 $\rightarrow$ 二次校验 `ps -o args=` 前缀防 PID 复用 $\rightarrow$ 发送 `SIGTERM` $\rightarrow$ 等待 `2.0s` $\rightarrow$ 拍摄 `after_host_footprint_mb` 快照 $\rightarrow$ 计算真实净释放值并原子追加至 `~/.mac-memory-guardian/history.json`。

---

## 3. 原生 macOS MenuBar App 架构（`app/`）

| 维度 | 实现方案与技术指标 |
| --- | --- |
| **窗口与状态栏机制** | `mygo.App.SetActivationPolicy(mygo.ActivationPolicyAccessory)` (`LSUIElement: true`) + `mygo.NewTray`（`trayGaugeIcon` 动态绘制 32×32 Retina 抗锯齿圆环进度图标）+ `mygo.NewFlyout({ Tray, Popover: true, Placement: PlacementBottom, Width: 416, Height: 596 })`（直接调用 AppKit 原生 `NSPopover`）。 |
| **Go ↔ WebView** | `GuardianService` 暴露 `Scan()`、`StopReviewed(token, csv)`、`GetSettings()`、`UpdateSettings(appearance, accentColor, theme)`、`ResetSettings()` 和 `Quit()`。主题不改变采样或授权契约。 |
| **设置持久化** | `~/.mac-memory-guardian/settings.json` 保存 `theme`、`appearance`、`accent_color`。主题白名单为 instrument、glass、flat、analog、soft、editorial。缺失或无效回退 instrument，其余字段独立规范化。原子重命名成功后才更新 Go 内存状态。系统外观通过 MyGo 同步。 |
| **采样趋势** | [trend.js](../app/web/trend.js) 仅消费面板收到的成功样本，使用时间戳和已测 MB 换算 GB，保留近 600 秒最多 600 个样本。无新增后台采样，不持久化，不进入决策或清理账本。 |
| **便携式自包含打包** | `app/mygo.json` 配置 `"resources": ["../engine"]`，`mygo build` 自动将 `engine/` 拷入 `Headroom.app/Contents/Resources/engine/`，`resolveEngineScript()` 基于 `os.Executable()` 相对路径动态定位。 |
