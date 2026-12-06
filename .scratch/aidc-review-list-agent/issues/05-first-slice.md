# 首个端到端验证切片是什么

Type: grilling
Interaction: HITL
Label: wayfinder:grilling
Status: claimed
Blocked by: 01, 02, 03, 04
Parent: [AIDC 审图与清单 Agent 路线探索](../map.md)
Depends on: [参考图库能支持哪些审图与清单任务](01-reference-drawings.md), [首阶段有哪些可信且可执行的审查依据](02-review-rules.md), [哪些图纸理解与清单提取路线值得对照](03-extraction-routes.md), [如何建立可信的分层评测与人工真值](04-evaluation-truth.md)
Informs: [审查工作台如何支持专业复核](08-review-workbench.md), [首版混合技术路线如何组合](09-hybrid-route.md), [路线规格是否足以进入原型验证](10-route-spec-gate.md)
Fact asset: [强电第一图包事实核查](../assets/05-strong-current-facts.md)

## Question

首个端到端验证切片应选择哪些强电／暖通审图问题类型与设备材料范围？其输入、结构化输出、排除项、跨专业关系、专业用户人工节点和完成标准分别是什么？

切片应能同时验证 **审图问题单** 与 **设备材料清单** 的价值及证据要求，但不能扩张成六专业大而全系统。选择输入时必须明确 **图包**、合同／任务书或内部审查基线、实际设计深度、版次和出图范围，不能把整卷 PDF 视为单一连续图包。

## Comments

- 2026-12-06 第一轮：用户全部接受推荐。首发候选为强电分册第一图包，估计物理页 2–24，边界待逐页核查；首批只纳入 BASE-01 内部基线、目录—图签一致性、CONS-01 设备跨图对账，ELEC-02 仅在证据与规则核读条件满足时启用。清单以实际设备级条目为主，材料不计算长度；来源观察先分列，实体归并后才汇总。设置图包索引、实体归并、规则适用性和最终导出四道人工确认节点。完成标准是可重放的垂直实验，不设生产准确率阈值。
