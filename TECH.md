# Headroom 技术架构与实现规范（TECH）

本文维护 Headroom 的核心检测/回收引擎架构、JSON IPC 数据契约，以及基于 **MyGo (`mygo.run`)** 构建的 macOS MenuBar 原生应用 `Headroom.app` 实现方案。

---

## 1. 仓库目录拓扑与单一事实源

```text
headroom/
├── PRD.md                           # 产品需求与安全红线规格
├── DESIGN.md                        # 设计宪章与 MenuBar 交互规范
├── TECH.md                          # 技术架构与契约文档（本文）
├── guidebook/                       # 规范文档同源映射（PRD.md / DESIGN.md / TECH.md）
├── engine/                          # 【唯一权威核心引擎】
│   ├── inspect_memory.py            # 内核采样 + 10条签名引擎 + 5重安全护栏回收 + 账本持久化 CLI
│   ├── signatures.json              # v0.1.0 机器可读签名库（App 与 Skill 共享）
│   └── case-ledger.md               # 实战案例与规则进化台账
└── apps/
    └── mygo-guardian/               # 【Headroom 原生 macOS MenuBar App 源码】
        ├── mygo.json                # MyGo 打包配置（LSUIElement: true，内置 engine 资源）
        ├── go.mod                   # Go 模块定义（依赖 github.com/egoist/mygo）
        ├── main.go                  # Go 后端服务 + AppKit Tray 状态栏应用
        └── web/index.html           # #03 热带青柠主题自适应 Liquid Glass 界面
```

---

## 2. 核心引擎技术原理（`engine/inspect_memory.py`）

1. **内核级 `libproc` 极速采样（`<500ms`）**：
   - 通过 `ctypes.CDLL("/usr/lib/libSystem.B.dylib")` 直接调用 Darwin 内核 `proc_pid_rusage(pid, RUSAGE_INFO_V4, &info)`，以微秒级延迟读取用户态所有进程的字节级 `ri_phys_footprint`。
2. **四项 100% 闭合内存对账算法**：
   - 解析 `vm_stat`（Page Size = `16384` Bytes）：
     - `App Memory (Reported) = Anonymous pages - Pages purgeable`
     - `Reported Used = App Memory + Pages wired down + Pages occupied by compressor`
     - `MADV_FREE Reusable Pool = max(0, Reported Used - Sum(All Process Footprints) - Wired - Compressed)`
3. **进程上下文丰富与 Ghost 血缘溯源**：
   - 分块批量调用 `lsof -Pan -p <pids> -a -d cwd -Fn` 与 `-iTCP -sTCP:LISTEN -Fn` 提取工作目录与监听端口；
   - 对 `PPID == 1` 的孤儿进程，先比对 `~/Library/LaunchAgents/*.plist` 自动保护受管常驻服务；对未注册孤儿调用 `ps eww -p <pid> -o command=` 扫描 `CLAUDECODE=`、`CODEX_HOME=`、`CURSOR_TRACE_ID=`、`VSCODE_PID=` 等环境变量指纹，还原其所属 Agent。
4. **程序化安全回收与自动记账事务（`execute_programmatic_reclaim`）**：
   - 执行 5 重代码级护栏校验 $\rightarrow$ 拍摄所属根宿主 `before_host_footprint_mb` 快照 $\rightarrow$ 二次校验 `ps -o args=` 前缀防 PID 复用 $\rightarrow$ 发送 `SIGTERM` $\rightarrow$ 等待 `2.0s` $\rightarrow$ 拍摄 `after_host_footprint_mb` 快照 $\rightarrow$ 计算真实净释放值并原子追加至 `~/.mac-memory-guardian/history.json`。

---

## 3. 原生 macOS MenuBar App 架构与性能基准

| 维度 | Headroom (`Headroom.app`) |
| --- | --- |
| **底层技术栈** | **Pure Go (无 cgo) + macOS 原生 `WKWebView` + `VibrancyGlass` + AppKit `NSStatusItem`** |
| **MenuBar 实现机制** | `mygo.App.SetActivationPolicy(mygo.ActivationPolicyAccessory)` (`LSUIElement: true` 无 Dock 图标) + `mygo.NewTray({ Icon, IconIsTemplate: true, MonospacedTitle: true })` + 无边框毛玻璃置顶 `NSPanel`（`Tray.Bounds()` 精确定位）。 |
| **便携式自包含打包** | `mygo build` 自动将 `engine/` 打包进 `Headroom.app/Contents/Resources/engine/`，运行时通过 `os.Executable()` 相对路径动态解析，开箱即用。 |
| **`.app` 包体积** | **`9.5 MB`** |
| **运行时自身内存 (Footprint / RSS)** | **`41.8 MB`** / 125.3 MB |
