# AIDC 审图与清单原型

轻量化公开技术穿刺：同一批页面分别经过原生解析、本地 OCR 和 `glm-5.3-flash`，三路观察统一落盘并分账。不是生产系统，不进行真实项目效能验收。

## 环境

需要 Python 3.11+。推荐使用 [uv](https://docs.astral.sh/uv/)：

```bash
uv run python -m aidc_review --help
```

依赖仅用于本地原型。PDF、渲染图和运行结果默认写到 `/tmp/opencode/aidc-prototype-runs`，不提交仓库。

## 第 1 步：冻结输入

```bash
uv run python -m aidc_review prepare \
  --pdf /tmp/opencode/05-strong-current-facts/3D-data-center-design-draw-strong-current.pdf \
  --run-id practice-native-ocr-glm \
  --round 1 \
  --mode practice
```

练习页固定为 8、12、17、22；锁定集与边界页配置已登记，但本阶段不运行锁定评测。任何 GLM 密钥只从环境变量读取，不得写入文件或命令参数。
