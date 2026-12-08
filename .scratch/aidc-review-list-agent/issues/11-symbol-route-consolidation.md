# UPS 符号双路线与母线—桥架关系观察如何收口

Type: prototype
Label: wayfinder:prototype
Status: resolved
Blocked by: 10
Parent: [AIDC 审图与清单 Agent 路线探索](../map.md)
Depends on: [首版混合技术路线如何组合](09-hybrid-route.md), [路线规格是否足以进入原型验证](10-route-spec-gate.md)
Specification: [AIDC 概要设计审图与清单 Agent 路线规格](../spec.md)
Commander decision: [决定 6](../commander-decisions.md)

## Question

2026-12-07 下午写出的 UPS 符号双路线（R1 矢量、R2 渲染模板、R3 GLM 补充）与母线—桥架关系观察，在页 19 按页定位设备区之后是否成立？用当前代码复跑 17–22 的数量是多少？5–10、12–15 的母线关系与桥架材料观察是否确实不生成设备候选？

owner 2026-12-08 把方向改为**泛化优先、验证后置**：只在这本强电卷内，把符号路线从"UPS 一种图元＋系统图一种版式"扩到更多设备类型（变压器、发电机、断路器、母线、桥架等，以开发页上能稳定取到的为准）和更多页型（母线平面页、桥架平面页、页 19 版式）；逐框目视核对不做，只留数量表。验收线：开发页上多设备、多页型跑通现有流水线（三路观察 → 三层 JSON → 实体 → 候选清单 → 工作台人工门），带证据链。追加交付物"展示包"。边界不变：不新增设备标签轮次，不触碰锁定集，不启动第 6 步；R2 只到 UPS 图元候选来源；R1 缺省不证明无设备；R3 无 bbox 即无效；母线关系与桥架材料观察永不生成设备候选。结果仍只是公开技术穿刺。

## Answer

**结论：符号路线已泛化到开发页全部页型并跑通现有流水线到工作台人工门；页 19 修复区域后两路一致为 40；17–22 整页两路逐页相等；平面页的 UPS 图元两路为 0；5–10、12–15 的关系观察 `device_candidates_created` 全为 0。所有候选未做逐框核对，人工门均未通过。**

### 1. 页 19 复验

- `locate_equipment_region` 选中 `right_two_thirds`（pt 1127–3382 × 0–2395；得分 left_half 75、right_half 17636、left_two_thirds 6820、right_two_thirds 17639）。
- R1 整页 40、区域内 40；R2 区域内 40（分数 0.83–0.98，全部 scale 1.0）。12-07 的 0/0 行作废，标注为"固定区域裁错，非真阴性"。
- 12-07 的页 19 超时原因：R2 当时用 `TM_CCORR_NORMED`＋阈值 0.60，在大白底上 23M 个位置成候选，IoU 抑制不可结束；本次恢复 `TM_CCOEFF_NORMED`＋局部极大值（`f930fbe`）。

### 2. 17–22 复跑数量（当前代码）

| 页 | 12-07 旧表 R1／R2 | 固定区域 R1／R2 | 整页 R1／R2 |
|---:|---|---|---|
| 17 | 5／10 | 10／10 | 90／90 |
| 18 | 10／10 | 10／10 | 90／90 |
| 19 | 0／0 | 0／0（区域裁错） | 40／40 |
| 20 | 10／10 | 10／10 | 90／90 |
| 21 | 0／10 | 10／10 | 80／80 |
| 22 | 5／10 | 10／10 | 50／50 |

旧表 R1 偏低是 `_inside_detail` 把 pt 图元框与 px 区域直接比较，不是漏检；修复后两路逐页相等。12-07 抽查摘要中"R1 漏检严重"据此改写；"不能用 R1 缺省证明无设备"保留。差异页没有需要补抽的框（按决定 6 不做逐框核对）。详见 [符号路线泛化数量表](../assets/symbol-route-2026-12-08.md)。

### 3. 泛化：更多设备类型与页型

- 复合图元簇（`89d74dc`）：每页输出按 10pt 尺寸档×内部闭合图形数分组的簇。系统图页 17–22 的簇为 20×40×4（= UPS，90／90／40／90／80／50）、260×90×30（18／18／8／18／16／10，未命名）、30×90×1（2／2／1／2／2／1，未命名）；平面页 5–10、12–15 每页 8–25 类簇，UPS 图元两路均为 0；20×20×2、10×10×1／×2、20×20×1 在多页以相同坐标出现，疑为图例／图签符号。给簇命名（变压器／发电机／断路器）留给人工确认节点。
- 页型：`DEVELOPMENT_PAGES` 与 `prepare --mode development`（`1428233`）让三路流水线在开发页 16 页上运行；`symbols --pages/--region detail|auto|full` 覆盖固定区域、页 19 版式与整页。
- 关系观察（`7229b30`、`f5861ba`）：页型改为 `RELATION_PAGES` 配置（原"页号 ≤10 即母线页"作废），三种观察每页都跑：长线 21275、原生材料文字 892、OCR 材料 12，合计 22179，`device_candidates_created` 全为 0（逐页表见 [关系观察数量表](../assets/relations-observations-2026-12-08.md)）。OCR 在平面页只命中说明栏误字，不足以做桥架材料观察。

### 4. 流水线贯通

`development-symbols/round-1`（三路：native 5959、local_ocr 370、multimodal `blocked`，16 页）→ `symbols-integrate`（`1428233`、`6d9ee93`）→ `round-1-symbols`：440 个 UPS 图元实体（每个都由 R1＋R2 两路命中）与 440 条 `pending` 候选，29548 条观察、440 实体、四道人工门 `pending`；`check` 通过（ELEC-02 资料不足、目录候选待复核）；`serve` 只读验证可打开，`/api/run`、`/api/equipment.csv`、`/api/export` 均正常。result SHA-256 `8d30690d19229a708192ccfeb94fa4942c569c959cbf0b0738f70effeae10be5`。

R1、R2 都记在 `native` 路线下，`producer.component` 分别为 `vector_glyph_v1`、`template_match_v1`；长线与原生材料文字走 `native`，OCR 材料文字走 `local_ocr`。理由见 [ADR-0001](../../../docs/adr/0001-symbol-candidates-never-become-devices-without-humans.md)。

### 5. 展示包

`.runs/review-2026-12-07/showcase/`：12 张带框裁图（jpg，宽 ≤1200px）＋`showcase.json`（页码、设备或页型、路线、原文／候选文字、bbox、一句话说明）＋`result.json`＋`three-route-counts.json`＋两张数量表。裁图只取开发页；裁图是候选展示，不是核对。生成命令 `showcase`（`54a7fe2`）。

### 6. R3

未运行：进程环境无 `GLM_API_KEY`／`ZHIPU_API_KEY`／`BIGMODEL_API_KEY`，按决定 6 不找密钥。12-07 的 R3 结果（21 条无 bbox 候选）不变。

### 7. 结论边界

- 两路数量相等不是设备真值；本票未做逐框目视核对（决定 6）。
- R1 缺省不证明无设备；R2 只到 UPS 图元候选来源；R3 无 bbox 即无效；母线关系与桥架材料观察永不生成设备候选。
- 簇是来源观察，不是设备类型；440 条候选与 4 个 round 8 变压器候选都等人工门。
- 只在强电卷公开图纸上成立，不跨卷、不外推真实项目，不宣称生产可用。

### 8. 现场

- 12-07 抽查结果原样入库 `374168b`；五个 worktree 用 `git worktree repair` 修到 `/home/user/project/explore/3D/.worktrees/`，未 prune；源图 SHA-256 核对一致。
- 测试 27 → 42 个，全部通过；提交直接在 `main`，已推送 `origin main`。

## Comments

- 2026-12-08 code-review（Standards + Spec 两轴，范围 `632c432..435ea62` 的 7 个提交：aca2cd6、8e07b66、6619c30、71259ad、402041e、0ae37a1、435ea62；对照 `spec.md` 第 1、4、6 节与票 09 决议）：

  **Standards**

  1. （硬，已修）`relations.material_observations` 把页面图写到写死的 `/tmp/opencode/aidc-relations-pNNN.png`，忽略 `--output-dir`；与仓库其他命令"产物进 output-dir"的约定不一致，换机器即不可用。→ `7229b30`。
  2. （硬，已修）`relations.busbar_observations` 把 `get_cdrawings()` 的原生坐标当像素坐标送进 `image_evidence`，后者会乘 `derotation_matrix`；平面页 5–15 全部旋转 90°，得到的 `pdf_pt_bl` 错位，且 `coordinate_source` 被标成 `render_estimated`。渲染层的约定是原生坐标走 `native_evidence`。→ `7229b30`，往返裁图测试覆盖 0°／90°／270°。
  3. （硬，已修）`run_symbol_experiment` 的 `_inside_detail` 用 pt 图元框比 px 区域，R1 只剩落在右半组的框；这是旧对比表 R1 偏低的真正原因。→ `89d74dc` 改为按 `pdf_pt_bl` → 显示像素后再比。
  4. （硬，已修）`render_ups_candidates` 的 `TM_CCORR_NORMED`＋0.60 在大白底上候选数≈区域像素数，`non_max_suppression` O(n²) 不可结束；页 19 因此超时。→ `f930fbe` 恢复 `TM_CCOEFF_NORMED`＋局部极大值＋每档上限。
  5. （判断）`locate_equipment_region` 按落在区域内的路径中心计数，不按面积归一，`*_two_thirds` 永远 ≥ 对应 `*_half`，两个 half 候选不可能胜出；页 19 的结果仍正确，但候选集有误导。本次只把全部候选得分写进结果，未改算法。
  6. （判断）`MATERIAL_KEYWORDS` 含 `UPS`，任何含 UPS 的文字都成材料观察；平面页若有 `UPS01` 设备标签会被记成 `cable_tray_or_cable`。本次平面页 OCR 未命中 UPS 标签，未改；列为后续建议。
  7. （判断）`kind=busbar_relation`、`relation_type=electrical_connection` 对"任何 ≥50pt 矢线"是过度命名（页 8 中位长度 110pt，最长为图框 4212pt）。保留代码字段，文档与 GLOSSARY 改用"母线关系观察＝候选长线"说明。
  8. （判断）`relations` 输出没有 `route_id`、轮次、生成器版本与状态，不走 `routes.observation()` 的观察 Schema（规格 6.1）。`symbols-integrate` 补齐了这些字段再入三层 JSON；独立实验文件仍是非 Schema 的中间产物。
  9. （判断）`run_relations` 用"页号 ≤10 即母线页"代替页型；目录在锁定页 2 不能读，但练习页目录行（8 母线平面、12 桥架平面）与研究票 01（p.5 有桥架规格）已说明假设不成立。→ `7229b30` 改为 `RELATION_PAGES` 配置且三种观察每页都跑。
  10. （判断，沿袭）`cv2` 在 `symbols.py` 直接 import 但 `pyproject.toml` 未声明（经 rapidocr 间接安装）；`run_symbol_experiment` 里有一段无操作的 `with pymupdf.open(source) as _: pass`；`symbol_report.fallback_summary` 之后有一行不可达的 `return`。均为 7 个提交之前或周边的既有问题，本次未改。
  11. （判断）新行为的测试只有 `is_material_text` 与 `pdf_box_to_pixels`，`locate_equipment_region`、`busbar_observations`、`material_observations` 无测试。本次补了 15 个。

  **Spec**

  1. 规格 3.3"桥架只作材料观察，不计算长度、不作为设备"：`material_observations` 以 `device_candidate=False`、`CABLE_TRAY_MATERIAL_ONLY` 落实，符合。`busbar_observations` 记录 `length_pt` 是几何属性而非算量，边界内。
  2. 规格 6.1"每条观察必须带 route_id、轮次、生成器版本和独立状态"：7 个提交的实验输出不带这些字段（见 Standards 8），作为独立实验文件可接受，但不能直接当观察层；本次经 `symbols-integrate` 补齐后入三层 JSON。
  3. 规格 6.2"证据记 coordinate_source=native／render_estimated"：长线被标成 `render_estimated`（实际是 native）——与 Standards 2 同一问题，已修。
  4. 规格 4.2"三条路线处理同一批页面"：R3 只在 R1 失败页（17、22）调用，是有意的"补充"设计，对比页已写明；仍与"同批页面"有偏差，记为原型的已知偏离。
  5. 规格 3.2／票 05 页面隔离：7 个提交只碰开发页（硬编码 17–22、5–10／12–15，`symbols-fallback` 拒绝 17–22 以外，`symbols-auto-page` 只允许 19），未触碰锁定页与边界页。符合。
  6. 规格 4.3／票 09"密钥只走环境变量、不入结果"：`--fallback` 走 `glm_system`，无密钥写入。符合。
  7. 票 09"GLM 只作候选、模型不作规则裁决"：R3 输出命名 `ups_label_candidates`，不生成实体。符合。
  8. 范围外：`locate_equipment_region`／`symbols-auto-page` 是为修复页 19 版式加的区域定位，规格未要求；作为原型的泛化步骤可接受，已随本票入库并记录。
  9. 实现看起来不对：`locate_equipment_region` 的打分使 half 候选不可达（同 Standards 5）；`_inside_detail` 单位错误（同 Standards 3）；`TM_CCORR_NORMED` 阈值（同 Standards 4）。

  汇总：Standards 11 条（4 条硬、已修；7 条判断，其中 3 条沿袭未改）；Spec 9 条（无缺项，1 条已知偏离，3 条与 Standards 同源已修）。只修了阻碍本次复验的 4 条，其余列为本票 Answer 第 3、7 节与 HANDOFF 下一步的建议，未顺手重构。
- 2026-12-08：按决定 6 收口。`Status: resolved`。
