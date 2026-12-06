# 首阶段有哪些可信且可执行的审查依据

Type: research
Interaction: AFK
Label: wayfinder:research
Status: resolved
Blocked by:
Parent: [AIDC 审图与清单 Agent 路线探索](../map.md)
Informs: [首个端到端验证切片是什么](05-first-slice.md)
Research branch: research/02-review-rules
Research worktree: .worktrees/02-review-rules
Research asset: [审查依据调查](../assets/research/02-review-rules.md)

## Question

首阶段强电、暖通动力及跨专业一致性检查可依据哪些中国大陆现行、权威且可追溯的规则来源？哪些候选检查具有明确适用条件和图纸证据，哪些必须保留人工判断或因概要设计信息不足而不能判断？

给出官方来源、版本／实施信息和公开获取限制，区分设计完整性、一致性、规则符合性与 AIDC 专项合理性；不把参考图库当作规范，不补写无法核验的条文。

## Answer

首阶段应分别处理设计完整性、图内／图间一致性、明确规则符合性和 AIDC 专项合理性，不能统一输出“合规通过”。“概要设计”不是《建筑工程设计文件编制深度规定（2016版）》单列的设计阶段；任何交付物检查前必须确认合同、任务书和对应深度。

研究提出 11 项有限候选检查，覆盖阶段与版本基线、交付完整性、设备／容量对账、数据中心等级与供电架构、UPS 分组、备用／应急回路、电气用房管线、冷源冗余、高密机柜气流组织和能耗分析入口。每项均附图纸证据、适用条件和停止条件，须经工程师确认后才能进入规则库。

数据中心 A/B/C 级与电力负荷等级不得自动映射；电源独立性、N/X、容量充分性、保护配合、冷负荷、容错和实际能效均保留人工复核。GB 50736、GB 50054 本次只取得官方公告，GB 40879 未形成可逐条复核的文本，因此未补写详细条文或限值。扫描规则编码前仍需双人核读，项目执行前还需复查正式版本、地方规则和供电条件。

主会话已抽查住建部官方页面，确认 S2 的实施信息、GB 50174-2017 的公告及强制性条文清单，以及 GB 55024-2022 的全文强制属性与研究记录一致。

研究资产：`research/02-review-rules` 分支，提交 `40eff7dfd63602a22082c7a3dbc3f1bf176000f9`；[首阶段审查依据调查](../../../.worktrees/02-review-rules/.scratch/aidc-review-list-agent/assets/research/02-review-rules.md)。
