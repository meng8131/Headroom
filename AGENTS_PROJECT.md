# Headroom 项目专属规范（AGENTS_PROJECT）

本文件是 Headroom 的唯一 AI 协作治理总纲，定义单一事实源路由、公开开源脱敏红线、五重进程安全边界、开发验证工作流及发布门禁。项目概览与快速启动见 [README.md](README.md)。

---

## 1. 单一事实源（SSoT）与防越界路由表

批准的变更直接**原位更新**目标权威文档，严禁在现行规范首尾堆叠版本历史补丁（版本演进唯一记录于 [guidebook/CHANGELOG.md](guidebook/CHANGELOG.md)）。

| 领域 | 唯一权威位置 | 核心职责 | 严禁跨界写入的内容 |
| --- | --- | --- | --- |
| **产品范围与安全红线** | [guidebook/PRD.md](guidebook/PRD.md) | 现行功能范围、四项闭合内存对账口径、10 条签名规则定义与五重安全回收红线 | 视觉色值细节、底层 Go/Python 代码片段 |
| **设计与交互基线** | [guidebook/DESIGN.md](guidebook/DESIGN.md) & [prototypes/_template.html](prototypes/_template.html) | Apple macOS HIG `NSPopover` 透明毛玻璃配方、`#03 热带青柠` 色标、阶段零交互原型母版 | 接口协议、未经批准的实心不透明遮罩或 Emoji 杂音 |
| **技术架构与数据契约** | [guidebook/TECH.md](guidebook/TECH.md) | `libproc` 内核采样原理、`engine/` JSON 契约、`app/` MyGo 架构与自包含打包规则 | 擅自变更业务规则、单次测试流水 |
| **机器可执行签名库与台账** | [engine/signatures.json](engine/signatures.json) & [engine/case-ledger.md](engine/case-ledger.md) | `SIG-001 ~ SIG-010` 规则检测器参数、宿主别名与脱敏案例台账 | 本机个人绝对路径、公司内部项目名或敏感凭据 |
| **版本发布记录** | [guidebook/CHANGELOG.md](guidebook/CHANGELOG.md) | 各版本发布范围、Git Tag、Commit 哈希与 DMG 校验摘要 | 现行规则的唯一正文 |

---

## 2. 公开开源仓库隐私与运行态安全红线

1. **公开仓库零个人信息（Zero-PII Iron Rule）**：
   - 本仓库对应公开 GitHub 仓库（`https://github.com/meng8131/Headroom.git`）。
   - **严禁在任何受 Git 跟踪的文件中出现个人本机路径（如 `/Users/<username>`）、内部项目/仓库名、企业内部域名、个人私有邮箱或 API Token**。
   - Git 提交统一使用 GitHub 官方隐私保护邮箱（`14783482+meng8131@users.noreply.github.com`）。
2. **五重防误杀进程安全护栏（代码级强制生效）**：
   - `engine/inspect_memory.py` 必须始终强制拦截：① `PID <= 1` 与 macOS 系统核心服务（`WindowServer`、`Finder`、`Dock`、`/System/*`）；② 当前调用链自身进程树；③ `/Applications/*.app` 根应用主进程（禁止直接关闭用户主窗口）；④ `~/Library/LaunchAgents` 已注册的常驻服务；⑤ 发送 `SIGTERM` 前必须比对 `ps -o args=` 前缀防 PID 复用。
   - **严禁执行 `sudo purge`**。
3. **本地过程稿与测试隔离（`work/`）**：
   - 调色试验台（如 `work/palette-studio.html`）、合成测试账本（`--history work/test-history.json`）及构建产物（`dist/`）一律置于 `.gitignore` 忽略目录，禁止提交入库。

---

## 3. 全局排查与分层验证工作流

修改 `engine/` 或 `app/` 后，交付前必须依次执行以下三步验证：

```bash
# 1. 引擎极速采样与防误杀护栏预演验证
python3 engine/inspect_memory.py --fast --reclaim-pids 1 --dry-run

# 2. Go 前端内嵌与单元测试验证
cd app && go test -v ./...

# 3. 公开仓库零敏感词回归扫描（必须输出 CLEAN）
grep -rnI -iE "/Users/|apple\.com" README.md AGENTS_PROJECT.md guidebook/ engine/ app/ || echo "CLEAN"
```

---

## 4. 版本同步与发布确认门禁

- **显式发布授权**：本地代码修改与编译不自动代表授权 `git push` 或更新 GitHub Release；每次推送远端或上传 Release `.dmg` 前须取得当次明确确认。
- **打包自包含校验**：执行 `mygo build` 生成 `.app` 与 `.dmg` 后，核实 `Headroom.app/Contents/Resources/engine/` 已完整随包嵌入。
