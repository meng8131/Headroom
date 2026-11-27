# Headroom 交互原型母版库（Prototypes）

本目录维护 Headroom 的阶段零（Stage 0）高保真交互原型母版与新特性派生线框稿。视觉与光学参数严格对齐 [../guidebook/DESIGN.md](../guidebook/DESIGN.md)。

---

## 1. 母版清单与权威依据

| 母版文件 | 对应线上视图 | 设计与业务依据 |
| --- | --- | --- |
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
