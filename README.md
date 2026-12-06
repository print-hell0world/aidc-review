# AIDC 审图与清单原型

轻量化公开技术穿刺：同一批页面并行经过原生解析、本地 RapidOCR 和 `glm-5.3-flash`，三路观察统一落盘并分账。不是生产系统，不进行真实项目效能验收。

## 环境与启动

需要 Python 3.11+。推荐使用 [uv](https://docs.astral.sh/uv/)，首次运行会安装 `pyproject.toml` 中声明的依赖：

```bash
uv run python -m aidc_review --help
```

PDF、页面图和运行结果默认写到 `/tmp/opencode/aidc-prototype-runs`，不提交仓库。GLM 密钥只从环境变量读取：`GLM_API_KEY`（兼容 `ZHIPU_API_KEY`／`BIGMODEL_API_KEY`）；可选配置为 `GLM_API_BASE`、`GLM_MODEL`。不要在命令参数、票据、源码或结果文件中写密钥。

## 第 1 步：冻结输入

```bash
uv run python -m aidc_review prepare \
  --pdf /tmp/opencode/05-strong-current-facts/3D-data-center-design-draw-strong-current.pdf \
  --run-id practice-three-routes \
  --round 1 \
  --mode practice
```

练习页固定为 8、12、17、22。锁定集和边界页已配置，但当前实现只允许练习模式；第 6 步双人真值与正式评测尚未开始。

## 第 2 步：三路并行观察

```bash
uv run python -m aidc_review run \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-1
```

原生、本地 OCR、GLM 三个 worker 并行处理相同页面，分别写 `observations-<route>.jsonl` 和 `route-status-<route>.json`。缺密钥时 GLM 明确记为 `blocked`，不发送请求，也不影响其他路线结果。

## 第 3 步：三层结果与指纹

```bash
uv run python -m aidc_review assemble \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-1
```

生成不可变观察、证据、实体、输出条目及 `result.json`／`result.sha256`，校验坐标和引用，并导出 `exports/equipment-items.csv`。

## 第 4 步：确定性检查

```bash
uv run python -m aidc_review check \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-1
```

实现目录候选、图包边界、同一实体对账、ELEC-02 分项资料不足和物理页 11 规则。测试：

```bash
uv run python -m unittest discover -s tests -v
```

## 第 5 步：工作台与人工审计

```bash
uv run python -m aidc_review serve \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-1 \
  --host 127.0.0.1 --port 8765
```

打开 <http://127.0.0.1:8765>。工作台提供三路状态、三栏证据视图、候选操作、四个人工门、追加式审计和 JSON／CSV 导出。本地服务没有生产安全能力，不用于真实项目。

## 图签与目录并入

```bash
uv run python -m aidc_review title-region \
  --pdf /tmp/opencode/05-strong-current-facts/3D-data-center-design-draw-strong-current.pdf \
  --output-dir /tmp/opencode/aidc-title-region-2026-12-07/round-1

uv run python -m aidc_review title-integrate \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-7 \
  --experiment-dir /tmp/opencode/aidc-title-region-2026-12-07/round-1

uv run python -m aidc_review check \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-7
```

图签步骤按旋转分流并按页型选择 DPI，四字段及证据进入 `title-fields.json` 和 `result.json`；目录—图签规则在工作台“图签与目录”页显示。

## 系统设备区对照

```bash
uv run python -m aidc_review system-region \
  --pdf /tmp/opencode/05-strong-current-facts/3D-data-center-design-draw-strong-current.pdf \
  --output-dir /tmp/opencode/aidc-system-region-2026-12-07/round-1
```

仅练习页 17、22，OCR 与 GLM 候选按直接图面标签精确核对，不自动归并或升级问题。

## 设备候选并入（不再读图）

```bash
uv run python -m aidc_review equipment-integrate \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-7 \
  --round8-dir /tmp/opencode/aidc-round8-2026-12-07/attempt-2 \
  --output-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-8-equipment

uv run python -m aidc_review serve \
  --run-dir /tmp/opencode/aidc-prototype-runs/practice-three-routes/round-8-equipment
```

仅复用 round 8 已保存的四个正确标签，生成四个实体和四条候选清单。所有条目与四个人工门均为 `pending`，GLM 只作无坐标候选；不执行新读图运行。

## 练习结果

见 `.scratch/aidc-review-list-agent/assets/prototype-practice-2026-12-07.md`。所有轮次（包括启动失败和路线失败）均保留并报告；观察数量不代表识别准确率。
