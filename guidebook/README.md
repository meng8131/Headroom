# Headroom 规范中心索引（Guidebook）

当前版本基线：**V0.2.0** · 仓库架构：代码仓一体底座（`engine/` + `app/` + `guidebook/`）

本目录是 Headroom 唯一现行活文档中心。所有获批准的产品、设计与技术变更直接**原位更新**对应文档，历史版本演进唯一记录于 [CHANGELOG.md](CHANGELOG.md)。

V0.2.0 的面板、内存口径和停止确认流程见 [Feature Pool](FEATURE_POOL.md) 与 [版本记录](CHANGELOG.md)。下列 V0.1.2 专题正文尚未全面同步。

---

## 1. 标准文档矩阵

| 文档 | 唯一职责 | 触发阅读与更新的典型场景 |
| --- | --- | --- |
| [Feature Pool](FEATURE_POOL.md) | 版本候选、开发状态、依赖与验收条件 | 规划与评审，未发布内容不写入现行规范 |
| [PRD.md](PRD.md) | 现行产品定位、四项闭合内存对账公式、10 条签名规则、三档自适应策略与五重安全红线 | 新增/调整内存检测维度、修改统计口径或安全护栏规则 |
| [DESIGN.md](DESIGN.md) | Apple macOS HIG `NSPopover` 透明毛玻璃光学配方、`#03 热带青柠` 色标、2x Retina 状态栏圆环仪表与交互契约（配套阶段零母版见 [../prototypes/_template.html](../prototypes/_template.html)） | 调整弹窗视觉样式、配色、字体层级、悬停按钮或展开抽屉交互 |
| [TECH.md](TECH.md) | `libproc` 内核采样原理、`engine/` JSON IPC 契约、MyGo `NewFlyout` 实现与自包含打包机制 | 修改 Python 引擎参数、Go 绑定服务接口、打包配置或性能优化 |
| [CHANGELOG.md](CHANGELOG.md) | 各版本发布范围、Commit 身份、Release DMG 摘要与关键演进记录 | 版本发布收尾、复盘历史变更 |

---

## 2. 按任务短阅读路径

- **调整 UI / 配色 / 弹窗交互**：先读 [AGENTS_PROJECT.md](../AGENTS_PROJECT.md) $\rightarrow$ [DESIGN.md](DESIGN.md) $\rightarrow$ 修改 `app/web/index.html` 或 `app/main.go`。
- **新增内存膨胀签名（经验蒸馏）**：先读 [PRD.md](PRD.md) $\rightarrow$ [engine/case-ledger.md](../engine/case-ledger.md) $\rightarrow$ 更新 `engine/signatures.json` 与 `engine/inspect_memory.py`。
- **打包发布新版本**：按 [AGENTS_PROJECT.md §3–4](../AGENTS_PROJECT.md) 执行单测、自包含 `.dmg` 构建与零 PII 脱敏扫描，最后更新 [CHANGELOG.md](CHANGELOG.md)。
