# aidc-review 端到端演示视频（2026-12-09）

交付文件：`aidc-review-demo-2026-12-09.mp4`。

- 1920×1080，30 fps，100 秒，H.264 / yuv420p。
- 烧录中文字幕；无旁白、无音乐、无音轨。
- 所有图纸和识别内容都来自 `.runs/review-2026-12-07/` 的真实产物。
- 画面只使用第 17、22 页及其设备裁图；没有使用锁定页，也没有改动 `assets/05`。
- 工作台段使用真实应用的逐步截帧，不使用 PIL 复刻界面。点击“接受”只发生在演示副本中，不构成项目验收，也不改写原始运行结果。

## 分镜与真实素材

| 时间 | 内容 | 真实素材（路径均相对仓库根目录） |
|---|---|---|
| 0–12 秒 | 一份 PDF → 第 17 页整页 → 推进到设备块 | `.runs/review-2026-12-07/runs/review-2026-12-07/round-7/pages/p017.png`；页名取自 `round-8-equipment/result.json` 的图签结果 |
| 12–28 秒 | 同一页分三格：拆文件的线条高亮；本机识字的文字框与所读文字；联网看图候选及无效位置 ✗ | 上述 `p017.png`；`round-8/p017-left-candidate-block.json` 中真实 OCR 与联网候选；`symbols/round-3-full/p017-symbols.json` 中真实图元位置 |
| 28–46 秒 | 变压器圆对、真实模板、同处互证；断路器“×”与 KB2 旁证；读出 MLVR303-3A-TR17 / 3150kVA | `showcase/transformer-glyph-p017.jpg`、`showcase/breaker-mark-p017.jpg`、`showcase/showcase.json`、`symbols/round-3-full/transformer-template.png`、`symbols/round-3-full/p017-symbols.json` |
| 46–59 秒 | 四条“待确认”候选与三条“资料不足”问题；不猜符合或不符合 | `runs/review-2026-12-07/round-8-equipment/result.json`、`runs/review-2026-12-07/round-8-equipment/exports/equipment-items.csv` |
| 59–81 秒 | 真实工作台：三栏 → 点候选 → 整页高亮并定位 → 接受 → 审计新增一行 | 同一真实运行目录的演示副本；由 `capture_workbench.py` 启动 main 中真实服务并用 Chromium 操作、截帧；审计说明行来自该副本实际新增的 `audit.jsonl`，不虚构审计页面 |
| 81–100 秒 | 清单表 + 问题单 + 点回原图证据；结尾边界卡 | 上述真实 CSV、`result.json` 与 `showcase/transformer-tag-p017.jpg`；边界为“都是候选、未逐框核对、人工门未过、联网看图本轮未参与” |

## 工具链

- Python 3.14（仓库 `.venv`）、Pillow、NumPy：版式、中文字幕、动画和真实截帧合成。
- Playwright + 系统 Chromium：`--headless --no-sandbox`，1920×1080 视口，对真实工作台点击并截图。浏览器展示层只隐藏运行编号、内部 ID、原始 JSON，保留全部功能区域和控件；英文状态通过同一显示映射译成中文。画面角落标明“界面为真实工作台录制，仅隐藏内部编号”。
- ffmpeg / libx264：从 raw RGB 帧直接编码 MP4；`CRF 20`、`-movflags +faststart`，不生成音轨。
- Noto Sans CJK SC：系统 `fonts-noto-cjk`，TTC 中使用简体中文字体索引。

## 重跑

在仓库根目录执行；依赖安装只需一次：

```bash
sudo apt-get install -y ffmpeg fonts-noto-cjk chromium
uv pip install --python .venv/bin/python playwright
```

先录制真实工作台，再生成整片。工作台录制要求“点候选 → 整页定位”已经进入 main；脚本会实际操作演示副本，不会写原始 `.runs`：

```bash
.venv/bin/python .scratch/aidc-review-list-agent/assets/demo/capture_workbench.py
.venv/bin/python .scratch/aidc-review-list-agent/assets/demo/generate_demo.py
```

只检查分镜（不写 MP4）：

```bash
.venv/bin/python .scratch/aidc-review-list-agent/assets/demo/generate_demo.py --storyboard
```

中间文件都在本目录的 `.cache/`，已被 `.gitignore` 排除。最终编码在真实工作台六张截帧不齐时直接失败，不会拿占位图生成成品。

## 成品验证结果

- 应用基线：`af8bafbadf4820335939e845423cfe556b3c0a7e`（定位功能已在 `origin/main`）。
- 实测：H.264 / yuv420p，1920×1080，30/1 fps，3000 帧，100.000 秒；只有一条视频流，无音频流。
- 文件大小：3,699,751 字节（约 3.53 MiB），低于 60 MB。
- SHA-256：`b448641524a34a7dc7293666b5a0ce63df95dd583c48238820f8c77669c53afb`。
- `ffmpeg -v error -i <成品> -f null -` 完整解码无错误；从成品 MP4 抽取 28 个时间点检查了六段分镜、中文字幕、真实整页与定位高亮、接受状态、审计说明和结尾边界卡。
- 原始 `round-8-equipment/audit.jsonl` 仍为 0 字节，原始结果指纹仍为 `890f439c20fe50189d7083a6f4c6c398047752d7d90d922bc97359c39f8c41ac`；真实接受操作只写入演示副本。

## 验证

```bash
ffprobe -v error -show_entries \
  stream=index,codec_name,codec_type,width,height,r_frame_rate,pix_fmt \
  -show_entries format=duration,size \
  -of json .scratch/aidc-review-list-agent/assets/demo/aidc-review-demo-2026-12-09.mp4
```

验收要求：只有一条视频流；1920×1080；30/1 fps；时长 100 秒；不超过 60 MB；无音频流。抽帧检查中文字幕、证据框、工作台定位和结尾边界说明。

## 单独片段

- `aidc-review-workbench-clip-2026-12-10.mp4`：整片 59–81 秒的工作台段单独截出（22 秒，1080p，无音轨），供单独演示"点候选 → 整页定位 → 接受 → 审计"。
