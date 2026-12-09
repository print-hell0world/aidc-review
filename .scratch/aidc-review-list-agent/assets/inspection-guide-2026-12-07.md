# 三路线原型检查指引

日期：2026-12-07  
用途：owner 亲手检查公开练习页的输入、三路输出、图签／目录结果、设备候选和工作台。不是双人真值、锁定集评测或生产验收。

## 1. 运行根目录

绝对路径：

```text
/home/user/project/explore/3D/.runs/review-2026-12-07
```

`.runs/` 已加入 `.gitignore`，所以 PDF、页面图、模型输入图和运行输出会保留在本机，但不会进入 Git。GLM 密钥与 baseURL 没有写入这些文件。

## 2. 源文件与运行顺序

- 源 PDF：`source/3D-data-center-design-draw-strong-current.pdf`
- 公开来源：<https://ccs.huaweicloud.com/docs/files/3D-data-center-design-draw-strong-current.pdf>
- SHA-256：`280ed4aa9334295d3bc265481ce51b5a1d0ba4e44317412e9d931d4d0845a7a7`
- 练习页：物理页 **8、12、17、22**；不触碰锁定集。

已按 README 顺序执行：`prepare → run → assemble → check → title-region → title-integrate → check → system-region → round8-labels → equipment-integrate`。`system-region` 是 round 8 所需候选来源；`equipment-integrate` 只拼装已有结果，不再读图。

## 3. 主三路输入输出怎么看

主运行目录：

```text
runs/review-2026-12-07/round-7
```

| 文件／目录 | 含义 | 建议检查方式 |
|---|---|---|
| `input-manifest.json` | 源文件哈希、练习页、页面框、旋转、DPI、路线与轮次 | 先核对四页、源哈希及旋转：页 8／12 为 90°，页 17／22 为 0° |
| `pages/p008.png` 等 | 程序渲染的完整页面图 | 与源 PDF 对应页对照 |
| `pages/p008-image.json` 等 | 页面图像素尺寸、DPI、哈希 | 检查模型输入与坐标换算所用页面是否一致 |
| `pages/p008-glm.jpg` 等 | 实际发送给 GLM 的缩放页面图 | 检查多模态路线看到的输入，不含密钥 |
| `frozen-extraction-instructions.json` | 冻结的抽取 Schema 与禁止外部知识／推断规则 | 确认没有答案、设备真值或锁定页内容 |
| `observations/native/pNNN.json` | 原生解析逐页文字、坐标与页面摘要 | 对照页面，查看乱码和文本层缺失 |
| `observations/local_ocr/pNNN.json` | 本地 RapidOCR 逐页文字、分数、证据框 | 检查误识别与框位置，不以数量代表准确率 |
| `observations/multimodal/pNNN.json` | GLM 候选文字、坐标、提供商和脱敏状态 | 特别检查幻觉、无 bbox、错误项目内容 |
| `observations-<route>.jsonl` | 对应路线四页观察的连续记录 | 用于程序读取；人工优先看上面的逐页 JSON |
| `route-status-<route>.json` | 路线状态、逐页观察数和耗时 | 快速核对三路是否均 completed |
| `run-summary.json` | 本轮三路汇总 | 检查是否有失败／部分路线 |

## 4. 图签、目录和系统区域

### 图签区 DPI／旋转对照

目录：`title-region/round-1/`

- `pNNN-dpi150-rot0.png` 等：所有图签区变体；150／288dpi × 0°／90°／270°。
- `pNNN-results.json`：每页全部变体的实际文字和四字段布尔结果。
- `title-region-results.json`、`title-region-summary.json`：全量与最佳变体汇总。
- 重点比较最佳图签：页 8／12 的旋转变体与页 17／22 的 0° 变体。

### 并入主结果

目录仍为 `runs/review-2026-12-07/round-7/`：

- `observations-title-region.jsonl`：正式图签步骤的观察与证据。
- `title-fields.json`：每页图号、完整图名、子项、阶段及其观察／证据引用。
- `title-step-summary.json`：图签并入状态。
- `checks.json` 和 `result.json`：在 `rule_evaluations` 中找 `DIRECTORY-TITLE-CANDIDATES`，查看四页目录—图签是否 `satisfied`。
- `result.sha256`：结果文件指纹。

### 系统设备区与 round 8

- `system-region/round-1/`：页 17、22 的 150／288dpi 系统区 OCR／GLM 原始结果，保留未命中和错误候选。
- `round-8/pNNN-dpi150-fixed-detail.png` 等：固定设备明细块，150／288／360dpi。
- `round-8/pNNN-left-candidate-block.png`、`pNNN-right-candidate-block.png`：OCR 候选聚合小块。
- `round-8/pNNN-*-candidate-block.json`：小块 OCR、GLM、组合评价和实际错误文字。
- `round-8/round8-results.json`：全部切法汇总。

## 5. 最终设备候选与工作台

最终目录：

```text
runs/review-2026-12-07/round-8-equipment
```

- `result.json`：图签、目录、三路观察、四个设备实体和四条候选清单的最终结果。
- `equipment-step.json`：四个标签的来源、OCR 证据和 GLM 无有效坐标的状态。
- `gates.json`：四个人工门；应全部为 `pending`，不得预先通过。
- `audit.jsonl`：人工操作日志；新生成时应为空。
- `exports/equipment-items.csv`：便于表格软件检查四条候选。
- `result.sha256`：最终结果指纹。

启动工作台：

```bash
cd /home/user/project/explore/3D
uv run python -m aidc_review serve \
  --run-dir /home/user/project/explore/3D/.runs/review-2026-12-07/runs/review-2026-12-07/round-8-equipment \
  --host 127.0.0.1 --port 8765
```

然后打开 <http://127.0.0.1:8765>。建议依次看：

1. 顶部三路状态与四个人工门；
2. 中间证据区；
3. 右侧“图签与目录”“设备材料清单”“检查覆盖范围”；
4. 底部完整 JSON。

候选操作会写审计并改变指纹；若只想保留初始状态，请先复制整个 `round-8-equipment` 目录再操作副本。

## 6. 本次结果与历史差异

### 三路逐页观察数（页 8／12／17／22）

| 路线 | 本次重跑 | 昨晚 round 7 | 差异 |
|---|---|---|---|
| 原生解析 | **6／113／1／1＝121** | 6／113／1／1＝121 | 无差异 |
| 本地 RapidOCR | **22／37／11／8＝78** | 22／37／11／8＝78 | 无差异 |
| GLM `glm-5.3-flash` | **16／21／29／26＝92** | 42／21／49／34＝146 | 页 8 −26、页 12 不变、页 17 −20、页 22 −8，合计 **−54** |

本次三路四页均 `completed`。GLM 输出数量变化明显，说明即使温度设为 0 也不能假定跨运行完全一致；应打开逐页 JSON 检查文字和证据，而不是把数量变化解释为质量升降。

### 图签、目录和设备候选

- 图签最佳变体有变化但仍全部读对四字段：页 8 本次为 150dpi／90°（昨晚 288dpi／90°）；页 12 本次为 288dpi／270°（昨晚 288dpi／90°）；页 17、22 均为 150dpi／0°，与昨晚一致。
- 四页目录—图签检查仍为 `satisfied`，无覆盖缺口。
- 本次 round 8 的固定明细块 288dpi 和候选小块再次读对四个目标标签及 3150kVA，最终仍为**四个实体、四条待确认候选清单**，四个人工门均 `pending`。
- 本次图签并入后的主结果有 436 条观察／436 条证据；设备并入后最终为 452 条观察、448 条证据。昨晚对应为 497／497 和 513／509，差异来自 GLM 整页观察减少、图签最佳变体文字数变化，以及四条 GLM 设备候选仍无有效坐标。
- 最终设备结果 SHA-256：`890f439c20fe50189d7083a6f4c6c398047752d7d90d922bc97359c39f8c41ac`。
- 工作台已做只读启动验证：HTML 可打开，四候选与四人工门均保持 pending。

## 6.1 2026-12-08 新增：符号路线泛化（开发页 5–10、12–15、17–22）

机器已从 `/home/hengyi/...` 迁到 `/home/user/...`；上面的 12-07 产物随 `.runs/review-2026-12-07/` 一起在本机，`/tmp/opencode` 不再存在。新增目录：

| 目录 | 含义 | 建议检查方式 |
|---|---|---|
| `symbols/round-2/` | 17–22 固定设备明细区的两路复跑（页 19 仍为 0/0，固定区域裁错） | `symbol-results.json` 看 `vector_count`／`render_count` |
| `symbols/round-2-full/` | 17–22 整页两路＋复合图元簇 | 两路逐页相等：90／90／40／90／80／50；`clusters` 是未命名的图元簇 |
| `symbols/plan-round-1/` | 平面页 5–10、12–15 整页 | UPS 图元两路均为 0；簇表见数量表第 4.2 节 |
| `symbols-auto-page/round-2/` | 页 19 按页定位设备区 | `auto-region-result.json`：right_two_thirds，R1／R2 均为 40 |
| `relations/round-1/` | 5–10、12–15 的长线／原生材料文字／OCR 材料文字 | 每页 `device_candidates_created=0`；页面图在 `pages/` |
| `runs/development-symbols/round-1/` | 开发页 16 页的三路运行（GLM `blocked`） | `route-status-*.json`、`result.json` |
| `runs/development-symbols/round-1-symbols/` | 票 11 整合后：440 个 UPS 图元实体、440 条 `pending` 候选、22179 条关系观察 | `result.json`、`exports/equipment-items.csv`、`gates.json`（全部 pending） |
| `symbols/round-3-full/` | 票 12：17–22 四类图元（`candidates` 按 ups／transformer／generator／breaker 分；`group_boxes` 为变压器—UPS 组框；`label-ocr/` 为组框 360dpi 裁图） | `pNNN-symbols.json` 的 `specs` |
| `symbols/plan-round-2/` | 票 12：平面页四类图元（三类均为 0，× 记号留观察层） | `specs` |
| `relations/round-2/` | 票 12：原生材料文字按行合并、带可读前缀 | `relation-results.json` |
| `runs/development-symbols/round-1-named-glyphs/` | 票 12 整合后：1468 个实体、1468 条 `pending` 候选、32526 条观察 | `result.json`、`gates.json`（全部 pending） |
| `showcase/` | 17 张带框裁图＋`showcase.json`（新增变压器、断路器、发电机条目） | 给讲解 HTML 用；裁图是候选展示，不是核对 |

启动票 12 整合后的工作台：

```bash
cd /home/user/project/explore/3D
uv run python -m aidc_review serve \
  --run-dir /home/user/project/explore/3D/.runs/review-2026-12-07/runs/development-symbols/round-1-named-glyphs \
  --host 127.0.0.1 --port 8765
```

按决定 6（泛化优先、验证后置），本次没有做逐框目视核对；12-07 的 40 框抽查结论保留在 `symbol-spot-check-summary-2026-12-07.md`。

## 7. 检查边界

- 所有设备条目仍是候选，四个人工门未通过；只限练习页和四个已读对标签。
- GLM 可能读对文字但没有有效坐标，也可能产生幻觉；不能单独作为清单或问题依据。
- 图签区局部成功不等于整页、设备区或跨项目能力。
- 双人独立真值、仲裁、正式锁定集、生产可用性和真实项目授权仍未开始。
- 440 条 UPS 图元候选与所有簇、长线、材料文字都未经人工确认；两路相等不是真值；R1 缺省不证明无设备；R3 本次未运行。
