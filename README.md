# AIDC 审图与清单原型

轻量化公开技术穿刺：同一批页面并行经过原生解析、本地 RapidOCR 和 `glm-5.3-flash`，三路观察统一落盘并分账。不是生产系统，不进行真实项目效能验收。

## 环境与启动

需要 Python 3.11+。推荐使用 [uv](https://docs.astral.sh/uv/)，首次运行会安装 `pyproject.toml` 中声明的依赖：

```bash
uv run python -m aidc_review --help
```

PDF、页面图和运行结果放在仓库内已 gitignore 的 `.runs/review-2026-12-07/`（源图在 `source/`，运行在 `runs/`，实验在各自子目录），不提交仓库；下文路径均相对仓库根目录。GLM 密钥只从环境变量读取：`GLM_API_KEY`（兼容 `ZHIPU_API_KEY`／`BIGMODEL_API_KEY`）；可选配置为 `GLM_API_BASE`、`GLM_MODEL`。不要在命令参数、票据、源码或结果文件中写密钥。

## 第 1 步：冻结输入

```bash
uv run python -m aidc_review prepare \
  --pdf .runs/review-2026-12-07/source/3D-data-center-design-draw-strong-current.pdf \
  --run-id practice-three-routes \
  --round 1 \
  --mode practice
```

练习页固定为 8、12、17、22。锁定集和边界页已配置，但当前实现只允许练习模式；第 6 步双人真值与正式评测尚未开始。

## 第 2 步：三路并行观察

```bash
uv run python -m aidc_review run \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-1
```

原生、本地 OCR、GLM 三个 worker 并行处理相同页面，分别写 `observations-<route>.jsonl` 和 `route-status-<route>.json`。缺密钥时 GLM 明确记为 `blocked`，不发送请求，也不影响其他路线结果。

## 第 3 步：三层结果与指纹

```bash
uv run python -m aidc_review assemble \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-1
```

生成不可变观察、证据、实体、输出条目及 `result.json`／`result.sha256`，校验坐标和引用，并导出 `exports/equipment-items.csv`。

## 第 4 步：确定性检查

```bash
uv run python -m aidc_review check \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-1
```

实现目录候选、图包边界、同一实体对账、ELEC-02 分项资料不足和物理页 11 规则。测试：

```bash
uv run python -m unittest discover -s tests -v
```

## 第 5 步：工作台与人工审计

```bash
uv run python -m aidc_review serve \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-1 \
  --host 127.0.0.1 --port 8765
```

打开 <http://127.0.0.1:8765>。工作台提供三路状态、三栏证据视图、候选操作、四个人工门、追加式审计和 JSON／CSV 导出。本地服务没有生产安全能力，不用于真实项目。

点右侧候选条目（或问题单），中间栏即显示该页整页图、画出这条的全部证据框并缩放到那一处；点图上的框反向选中所属条目，↑↓ 切换条目，滚轮缩放、拖动平移。整页图先用运行目录已有的 `pages/pNNN.png`，没有时复用同一份输入在其他轮次渲染过的页，仍没有才按运行的 DPI 渲染；锁定页一律不读不渲染。首次打开没人渲染过的重页（如页 9）会在服务进程里渲染，`serve` 也用 `systemd-run --user --property=MemoryMax=10G` 启动。

## 图签与目录并入

```bash
uv run python -m aidc_review title-region \
  --pdf .runs/review-2026-12-07/source/3D-data-center-design-draw-strong-current.pdf \
  --output-dir .runs/review-2026-12-07/title-region/round-1

uv run python -m aidc_review title-integrate \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-7 \
  --experiment-dir .runs/review-2026-12-07/title-region/round-1

uv run python -m aidc_review check \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-7
```

图签步骤按旋转分流并按页型选择 DPI，四字段及证据进入 `title-fields.json` 和 `result.json`；目录—图签规则在工作台“图签与目录”页显示。

## 系统设备区对照

```bash
uv run python -m aidc_review system-region \
  --pdf .runs/review-2026-12-07/source/3D-data-center-design-draw-strong-current.pdf \
  --output-dir .runs/review-2026-12-07/system-region/round-1
```

仅练习页 17、22，OCR 与 GLM 候选按直接图面标签精确核对，不自动归并或升级问题。

## 设备候选并入（不再读图）

```bash
uv run python -m aidc_review equipment-integrate \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-7 \
  --round8-dir .runs/review-2026-12-07/round-8/attempt-2 \
  --output-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-8-equipment

uv run python -m aidc_review serve \
  --run-dir .runs/review-2026-12-07/runs/review-2026-12-07/round-8-equipment
```

仅复用 round 8 已保存的四个正确标签，生成四个实体和四条候选清单。所有条目与四个人工门均为 `pending`，GLM 只作无坐标候选；不执行新读图运行。

## 练习结果

见 `.scratch/aidc-review-list-agent/assets/prototype-practice-2026-12-07.md`。所有轮次（包括启动失败和路线失败）均保留并报告；观察数量不代表识别准确率。

## 开发页模式与符号路线（2026-12-08）

开发页 = 强电卷物理页 5–10、12–15、17–22（`config.DEVELOPMENT_PAGES`），不含锁定页和边界页。`prepare --mode development` 允许在这 16 页上跑同一条三路流水线；锁定集与边界模式仍被 `run` 拒绝。GLM 无密钥时 `multimodal` 路线记为 `blocked`，不发请求。

```bash
PDF=.runs/review-2026-12-07/source/3D-data-center-design-draw-strong-current.pdf
RUNS=.runs/review-2026-12-07/runs
uv run python -m aidc_review prepare --pdf $PDF --run-id development-symbols --round 1 --mode development --output-root $RUNS
uv run python -m aidc_review run --run-dir $RUNS/development-symbols/round-1
uv run python -m aidc_review assemble --run-dir $RUNS/development-symbols/round-1
uv run python -m aidc_review check --run-dir $RUNS/development-symbols/round-1
```

### `symbols`：UPS 图元双路线与复合图元簇

```bash
uv run python -m aidc_review symbols --pdf $PDF --pages 17 18 19 20 21 22 --region full \
  --output-dir .runs/review-2026-12-07/symbols/round-2-full
```

- 只接受开发页；`--region detail`（17–22 的固定设备明细区）／`auto`（按页内容选区域，用于页 19 版式）／`full`（整页）；`--specs ups transformer breaker generator` 选择要跑的命名图元（默认全部）。
- 命名图元（2026-12-08 票 12）：`ups`（闭合外框 16–21 × 38–47pt 含内部闭合图形）、`transformer`（上下相切的两个 6.6pt 贝塞尔圆，上圆内有三角）、`generator`（25–40pt 的多边形环内含更小的环）、`breaker`（导线上 1.2–2.8pt 的"×"记号，落在 260×90 的变压器—UPS 组框内才算 `in_group`）。
- R1 是矢量形状特征；R2 是第二路：ups／transformer／generator 用页 17／22 参考图元切出的渲染模板（8 个缩放档 `TM_CCOEFF_NORMED`，阈值 0.74，只取局部极大值）；breaker 的"×"太小不能做模板，用组框 360dpi OCR 读到的相邻文字（KB／QF／AF／KA 等）作第二路。
- 每页另输出复合图元簇（按 10pt 尺寸档与内部图形数分组），是跨设备类型的来源观察，不预设设备名称。
- 结论边界：R1 缺省不证明无设备；R2 只到图元候选来源，不到清单条目；两路数量相等不是真值；相邻文字只是旁证，不是设备身份。

### `symbols-auto-page` 与 `symbols-fallback`

```bash
uv run python -m aidc_review symbols-auto-page --pdf $PDF --page 19 --output-dir .runs/review-2026-12-07/symbols-auto-page/round-2
uv run python -m aidc_review symbols-fallback --pdf $PDF --pages 17 22 --output-dir <新目录>   # 仅限 17–22；需 GLM 密钥
```

`symbols-auto-page` 用 `locate_equipment_region` 在四个候选区域里选矢量路径中心最多的一个再跑两路；`symbols-fallback`（R3）只在有 GLM 密钥时运行，无有效 bbox 的候选即无效，不得补齐清单。本次 R3 未运行。

### `relations`：母线关系与桥架材料观察

```bash
uv run python -m aidc_review relations --pdf $PDF --output-dir .runs/review-2026-12-07/relations/round-1
```

页型由 `RELATION_PAGES` 配置（5–10 母线平面、12–15 桥架平面），三种观察在每页都运行：≥50pt 的矢量长线（`busbar_relation`，native）、PDF 文本层含桥架／电缆关键词的词（`native_material_text`，native）、120dpi OCR 含关键词的文字（`material_observation`，local_ocr）。每页 `device_candidates_created` 固定为 0；长线不计算长度，不作为设备。页面图写入 `--output-dir/pages/`。

### `symbols-integrate`：进入三层 JSON 与工作台（不再读图）

```bash
uv run python -m aidc_review symbols-integrate \
  --run-dir $RUNS/development-symbols/round-1 \
  --symbols-dir .runs/review-2026-12-07/symbols/round-2-full \
  --symbols-dir .runs/review-2026-12-07/symbols/plan-round-1 \
  --relations-dir .runs/review-2026-12-07/relations/round-1 \
  --output-dir $RUNS/development-symbols/round-1-symbols
uv run python -m aidc_review serve --run-dir $RUNS/development-symbols/round-1-symbols --host 127.0.0.1 --port 8765
```

R1 与 R2 候选按重叠（IoU ≥ 0.3）配成实体：ups／transformer／generator 要两路都命中才成实体（`corroborated_by_both_routes=true`），breaker 要有相邻 OCR 文字才成实体；只有一路的候选留在观察层。每个图元实体生成一条 `pending` 候选条目（`name_raw` 为 UPS／transformer／generator／breaker，`counting_scope=glyph_candidate`，`spec_raw` 为相邻文字，未经核对）。非 UPS 簇与关系观察只进观察层。四道人工门全部 `pending`。

### `showcase`：带框裁图与清单

```bash
uv run python -m aidc_review showcase --pdf $PDF --items <items.json> --output-dir .runs/review-2026-12-07/showcase \
  --extra-file 'result.json=<路径>' --extra-file 'three-route-counts.json=<路径>'
```

`items.json` 每项含 `id、page、label、route、text、bbox_pdf_pt_bl、note`；裁图只取开发页，jpg 宽 ≤1200px，附 `showcase.json`。裁图只是候选的展示，不是核对结果。

### 本次数量（2026-12-08/09）

见 [符号路线泛化数量表](.scratch/aidc-review-list-agent/assets/symbol-route-2026-12-08.md)、[关系观察数量表](.scratch/aidc-review-list-agent/assets/relations-observations-2026-12-08.md) 与 [给设备图元命名数量表](.scratch/aidc-review-list-agent/assets/named-glyphs-2026-12-08.md)：系统图页 17–22 UPS 整页两路逐页相等（90／90／40／90／80／50），变压器 18／18／8／18／16／10（R1 与组框数逐页相等），发电机 17／17／8／18／16／10，断路器"×"组内 13／组；平面页 5–10、12–15 四类图元两路均为 0；关系观察 22179 条，`device_candidates_created` 全为 0；开发页运行 `development-symbols/round-1-named-glyphs` 有 1468 个图元实体（UPS 440、断路器 860、变压器 82、发电机 86）与 1468 条 `pending` 候选，四道人工门均未通过。所有结果只在强电卷公开图纸上成立，不构成生产可用证据。

重任务（页 9 有 487 万条矢量路径，峰值约 8 GB）一律串行，并用 `systemd-run --user --property=MemoryMax=10G ...` 跑，避免并行把内存打满。
