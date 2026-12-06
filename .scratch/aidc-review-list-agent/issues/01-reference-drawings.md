# 参考图库能支持哪些审图与清单任务

Type: research
Interaction: AFK
Label: wayfinder:research
Status: resolved
Blocked by:
Parent: [AIDC 审图与清单 Agent 路线探索](../map.md)
Informs: [首个端到端验证切片是什么](05-first-slice.md)
Research branch: research/01-reference-drawings
Research worktree: .worktrees/01-reference-drawings
Research asset: [参考图库调查](../assets/research/01-reference-drawings.md)

## Question

六卷参考图库的可访问性、页数、文本层、矢量／栅格特征、图纸深度、设备表、图号页码、坐标与跨图引用情况分别如何，能够证据充分支持哪些 **审图问题单** 与 **设备材料清单** 任务？

调查至少抽样强电和暖通动力并兼顾其他专业，记录可复现方法、样本范围、证据和限制；不得把样本结论外推为全库事实。

## Answer

六卷均可无认证直取，合计 300 个 PDF 物理页、714,794,646 字节；完整文件的长度与 SHA-256 已记录。文本层普遍不可靠，大量内容被轮廓化为矢量路径，局部又嵌有栅格图像，不能只靠文本提取，也不能按纯扫描 PDF 处理。

卷内存在多个 **图包**、目录、图号和日期，物理页码不能贯穿映射目录序号。入口“概要设计”、部分图签“施工图”及“厂家图为准”等备注并存，设计阶段、用途和出图范围必须逐图包确认。

资料可支持目录—图签一致性、版本与 **检查覆盖范围**、跨图引用、强电／暖通系统—平面对账，以及带页码、区域和数量依据的设备材料提取；不能直接生成施工级 **工程量清单（BOQ）**、完整项目采购数量、自动规范通过结论或精确三维碰撞／算量。暖通动力 p.37 的目录图号 `02-DH-A01` 与同页图签 `01-DH-A01` 不一致，已经主会话查看目录及图签裁剪图复核，可作为待工程师确认的问题单样例。

全部 300 页仅做机械扫描和缩略图巡查，语义人工抽样为 41 页；未进行全库 OCR、逐实例标注或 CAD／BIM 复原，样本结论不得外推为全库事实。

研究资产：`research/01-reference-drawings` 分支，提交 `7b2add87f60278899f59289d204341b84df5886a`；[参考图库调查](../../../.worktrees/01-reference-drawings/.scratch/aidc-review-list-agent/assets/research/01-reference-drawings.md)。
