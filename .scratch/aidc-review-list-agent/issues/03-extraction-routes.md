# 哪些图纸理解与清单提取路线值得对照

Type: research
Interaction: AFK
Label: wayfinder:research
Status: resolved
Blocked by:
Parent: [AIDC 审图与清单 Agent 路线探索](../map.md)
Informs: [首个端到端验证切片是什么](05-first-slice.md), [首版混合技术路线如何组合](09-hybrid-route.md)
Research branch: research/03-extraction-routes
Research worktree: .worktrees/03-extraction-routes
Research asset: [提取路线调查](../assets/research/03-extraction-routes.md)

## Question

针对文本、矢量与栅格可能混合的工程 PDF，确定性 PDF／CAD 解析、OCR／视觉模型、多模态语言模型以及规则与计算工具应如何组成可比较的候选路线，才能输出带坐标的结构化设备材料数据并支撑图纸审查？

以官方文档、源代码、原始论文等一手来源比较能力、输入要求、局限和可替换组件，提出对照实验及回退路径；不预设多 Agent 或特定供应商就是答案。

## Answer

在统一的观察与 **证据链** 协议下对照四条路线：R1 确定性 PDF／CAD 解析、R2 OCR／专用视觉、R3 多模态直取，以及 R4 原生优先、按需调用视觉／多模态模型的结构化混合路线。R4 只获得优先验证资格，并未被预先宣布胜出。

所有条目保存文件版本、页码、图签图号、统一坐标与变换、原文或图形证据及组件版本；明细表数量、平面符号实例和说明文字先作为不同观察保存，未经归并依据不得相加。单位、计算和规则执行由确定性工具承担。编排先以显式状态机为基线，再单独比较有界单 Agent，首轮不引入多 Agent。

研究给出四项对照实验、分层指标、组件替换约束和逐级回退路径。尚未实际运行图纸实验，因此不能给出路线精度、成本优胜者或生产验收阈值。

研究资产：`research/03-extraction-routes` 分支，提交 `60291b4160a0700946c239eeb4a51a261602022c`；[图纸理解与清单提取路线调查](../../../.worktrees/03-extraction-routes/.scratch/aidc-review-list-agent/assets/research/03-extraction-routes.md)。
