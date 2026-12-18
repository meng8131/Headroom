# Headroom 交互原型母版库（Prototypes）

本目录维护 Headroom 的阶段零（Stage 0）高保真交互原型母版与新特性派生线框稿。视觉与光学参数严格对齐 [../guidebook/DESIGN.md](../guidebook/DESIGN.md)。

---

## 1. 母版清单与权威依据

| 母版文件 | 对应线上视图 | 设计与业务依据 |
| --- | --- | --- |
| [V0.3.0 主题与建议](themes.html) | 精密监控默认。通过齿轮体验六主题，外部控制切换深浅色和有无建议。模拟数据仅供查看，复用同一仓库的 app/web 资源，请保留相对目录。 | [设计规范](../guidebook/DESIGN.md) |
| [V0.2.0 四档占用仪表盘](pressure-four-wireframe.html) | 已确认并接入开发版。以进程实占占物理内存的比例分档，支持四档、未知与深浅色切换 | [Feature Pool](../guidebook/FEATURE_POOL.md) |
| [V0.2.0 内存分类](memory-breakdown-wireframe.html) | 第十版已确认并接入开发版。恢复四色分段条和两列图例，保留进程实占下的两个入口 | [Feature Pool](../guidebook/FEATURE_POOL.md) |
| [V0.2.0 资源判断与复测](decision-wireframe.html) | 第九版及按钮旁确认条已确认。状态与建议直达列表或实例，AI 宿主可展开，模拟执行和复测 | [Feature Pool](../guidebook/FEATURE_POOL.md) |
| [V0.2.0 建议与清理记录](instance-selection-wireframe.html) | 第八版对照。首页滚动查看建议，点行处理实例，清理记录独立查看历史 | [Feature Pool](../guidebook/FEATURE_POOL.md) |
| [V0.2.0 结构化建议](recommendations-wireframe.html) | 第五版对照。建议详情查看全部与清理记录，点击行进入实例选择。含四种模拟场景 | [Feature Pool](../guidebook/FEATURE_POOL.md) |
| [V0.2.0 状态与建议](status-advice-wireframe.html) | 第四版对照。首页状态区直达 Top 10 应用或 AI 专项，建议区打开建议详情，模拟选择与已清理记录 | [Feature Pool](../guidebook/FEATURE_POOL.md) |
| [V0.2.0 回收确认](reclaim-wireframe.html) | 第一版对照，默认并排演示发现、全保留初态和单选示例。点击「检查并选择」从头操作 | [Feature Pool](../guidebook/FEATURE_POOL.md) · HR-201 至 HR-205 |
| [`_template.html`](_template.html) | macOS MenuBar 状态栏 + `416 × 596 pt` 原生 `NSPopover` 透明毛玻璃主窗口（含 `Top 应用` 子进程抽屉与 `AI 专项` 四分类视图） | 视觉规范：[../guidebook/DESIGN.md](../guidebook/DESIGN.md)<br>业务规则：[../guidebook/PRD.md](../guidebook/PRD.md)<br>生产源码：[../app/web/index.html](../app/web/index.html) |

---

## 2. 标准派生方式（严禁直接将 `_template.html` 改写为单次需求稿）

1. **复制派生**：每次探索新特性或改版局部交互前，先复制 `_template.html` 为独立文件：
   ```bash
   cp prototypes/_template.html prototypes/<feature-slug>-wireframe.html
   ```
2. **多方案比选**：`_template.html` 内置 **「双屏并排对比 (Side-by-Side) / 单屏专注 (Single Focus)」** 切换器，可在左窗保留现行基线（Baseline），在右窗实现新方案（Variant A/B）供直观比选。
3. **母版更新纪律**：仅当新特性正式合并进 `app/web/index.html` 上线后，才将稳定结构同步回 `_template.html`。

---

## 3. 代码内四大修改锚点（Modification Anchors）

派生新原型时，优先在 `_template.html` 的以下四个注释锚点区域内增量修改，保持外层 macOS 壁纸透光画布与 `NSPopover` 外壳不变：

1. **`/* [ANCHOR: FEATURE_CSS] */`**：当期新增组件或局部改版的 CSS 样式；
2. **`<!-- [ANCHOR: TARGET_ZONE] -->`**：Popover 内部核心视图挂载区；
3. **`// [ANCHOR: MOCK_DATA]`**：脱敏虚构业务数据集（覆盖正常洁净态、发现膨胀告警态、空状态与极端多进程态）；
4. **`// [ANCHOR: INTERACTION]`**：状态切换、子进程展开、方案 A/B 切换与模拟清理事件逻辑。

---

## 4. 交付前离线自检清单

- [ ] **单文件零外链依赖**：所有图标采用内联 SVG，断网双击即可在浏览器完整打开；
- [ ] **公开仓库零 PII**：Mock 数据仅使用通用应用名（如 `VS Code`、`Cursor`、`ChatGPT`、`Claude`、`Safari`），不含个人路径或内部项目名；
- [ ] **深/浅色毛玻璃透光双验**：通过顶部控制栏切换「深色 macOS 壁纸 / 浅色 macOS 壁纸」，确认两种模式下文字对比度均清晰锐利、无泛白灰雾；
- [ ] **状态覆盖完整**：切换「告警待释放态 / 100% 洁净态」及「Top 应用 / AI 专项（汇总·宿主·服务·MCP）」，确认无折行或溢出。
