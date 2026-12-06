# 如何建立可信的分层评测与人工真值

Type: research
Interaction: AFK
Label: wayfinder:research
Status: resolved
Blocked by:
Parent: [AIDC 审图与清单 Agent 路线探索](../map.md)
Informs: [首个端到端验证切片是什么](05-first-slice.md)
Research branch: research/04-evaluation-truth
Research worktree: .worktrees/04-evaluation-truth
Research asset: [评测与真值调查](../assets/research/04-evaluation-truth.md)

## Question

如何分别评测图纸解析、实体与数量提取、问题检出、规则推理、证据定位和人工修正成本，并为公开参考语料与真实项目数据建立可信真值、人工复核和基线对照？

明确指标口径、标注单位、严重度、双重复核／分歧处理、数据泄漏防控以及“未检查／无法判断”的记录方式；不在没有基线数据时虚构生产验收阈值。

## Answer

采用图纸解析、实体与数量、问题检出、规则推理、证据定位、人工修正成本六层独立指标，并做端到端消融对照。最小真值集全部双人独立复核，保留原始标签、先计算一致性再仲裁；测试按项目／图纸谱系隔离，公开参考语料与真实项目分账，未检查、无法判断、不适用和已检查未确认问题分别记录。

当前没有真实项目、双人标注结果或系统基线，因此本结果是评测协议而非实测结论，不设置生产验收阈值，也不能据此宣称节省人工成本。

研究资产：`research/04-evaluation-truth` 分支，提交 `9c97b0ddde4f8c246451ef6a5b9405c9c6895251`；[分层评测与人工真值协议](../../../.worktrees/04-evaluation-truth/.scratch/aidc-review-list-agent/assets/research/04-evaluation-truth.md)。
