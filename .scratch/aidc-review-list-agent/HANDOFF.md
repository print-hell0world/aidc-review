# AIDC 审图与清单 Agent：交接与重启规划

> 交接日期：2026-12-06  
> 当前状态：**已暂停；四项研究完成，等待首个 HITL 决策**  
> 主工作区：`/home/hengyi/project/explore/3D`  
> 主分支：`main`  
> 交接前主分支提交：`75b665e`；交接文档提交以 `git log -1` 为准。

## 1. 一句话恢复入口

在新会话中提供以下指令即可恢复：

> 继续 Wayfinder 地图 `.scratch/aidc-review-list-agent/map.md`。先读同目录 `HANDOFF.md`、根目录 `AGENTS.md` 和 `GLOSSARY.md`，再从《首个端到端验证切片是什么》开始；遵循每个会话只解决一票（研究票例外）和 HITL 决策规则。

地图是规范入口：[AIDC 审图与清单 Agent 路线探索](map.md)。当前仍处于**路线规划**，不是生产系统实施阶段。

## 2. 当前目的地与暂停点

目的地是形成可进入原型验证的《AIDC 概要设计审图与清单 Agent 路线规格》，锁定：

- 首个端到端验证切片；
- 混合技术路线；
- 专业工程师复核工作流；
- 分层评测与人工真值协议；
- 真实项目数据和部署关卡；
- 未决风险及停止条件。

暂停时，四项 AFK 研究均已完成并登记到主分支。《首个端到端验证切片是什么》已经解除全部研究阻塞，但尚未认领或回答。

## 3. 仓库、分支与 worktree

### 3.1 主工作区

- 主分支在交接前依次完成：
  - `54fbfb4`：建立探索地图与决策票；
  - `ee86a04`：分配研究分支与本地 worktree；
  - `0ecfd69`：登记分层评测研究；
  - `78c3e17`：登记图纸提取路线研究；
  - `45dcbfc`：登记参考图库研究；
  - `75b665e`：登记权威审查依据研究。
- 交接时主工作区和四个研究 worktree 均无未提交变更。
- 仓库使用仓库级提交身份 `OpenCode Agent <opencode-agent@localhost>`，未修改全局 Git 身份。
- 当前**没有远程仓库**，所有提交和分支只保存在本机；未推送、未建 PR。
- `.worktrees/` 已在 `.gitignore` 中排除，避免嵌套 worktree 污染主工作区状态。

### 3.2 四个研究 worktree

| 研究票 | 本地 worktree | 研究分支 | 研究提交 |
|---|---|---|---|
| 《参考图库能支持哪些审图与清单任务》 | `.worktrees/01-reference-drawings` | `research/01-reference-drawings` | `7b2add87f60278899f59289d204341b84df5886a` |
| 《首阶段有哪些可信且可执行的审查依据》 | `.worktrees/02-review-rules` | `research/02-review-rules` | `40eff7dfd63602a22082c7a3dbc3f1bf176000f9` |
| 《哪些图纸理解与清单提取路线值得对照》 | `.worktrees/03-extraction-routes` | `research/03-extraction-routes` | `60291b4160a0700946c239eeb4a51a261602022c` |
| 《如何建立可信的分层评测与人工真值》 | `.worktrees/04-evaluation-truth` | `research/04-evaluation-truth` | `9c97b0ddde4f8c246451ef6a5b9405c9c6895251` |

研究分支是调查资产，**不按实施分支合并**。主分支票文件保存答案摘要、分支、提交和可读资产链接。

保留这些 worktree，因为主分支票文件中的研究资产链接指向它们。如果 worktree 丢失，研究内容仍在对应 Git 分支中，可用以下形式恢复查看：

```bash
git show research/01-reference-drawings:.scratch/aidc-review-list-agent/assets/research/01-reference-drawings.md
```

其他研究分支使用相同路径规则。不要因 `/tmp/opencode` 被清理而认为研究丢失；临时 PDF 和渲染图不是交接依赖，研究报告记录了原始 URL、哈希与复核命令。

## 4. 已完成研究及资产入口

1. [参考图库能支持哪些审图与清单任务](issues/01-reference-drawings.md)  
   六卷共 300 页，可公开直取；文本层普遍不可靠，且矢量与栅格混合。必须先划分 **图包**、确认设计深度和出图范围，再做一致性审查与页域受限的设备材料提取。  
   [完整调查](../../.worktrees/01-reference-drawings/.scratch/aidc-review-list-agent/assets/research/01-reference-drawings.md)

2. [首阶段有哪些可信且可执行的审查依据](issues/02-review-rules.md)  
   形成 11 项有限候选检查及适用条件、证据和停止条件；规则必须来自版本明确的官方依据，并经专业工程师确认。  
   [完整调查](../../.worktrees/02-review-rules/.scratch/aidc-review-list-agent/assets/research/02-review-rules.md)

3. [哪些图纸理解与清单提取路线值得对照](issues/03-extraction-routes.md)  
   提供确定性解析、OCR／视觉、多模态直取、结构化混合四条对照路线，以及共同证据协议和四项实验；混合路线只有优先验证资格，尚未被选定。  
   [完整调查](../../.worktrees/03-extraction-routes/.scratch/aidc-review-list-agent/assets/research/03-extraction-routes.md)

4. [如何建立可信的分层评测与人工真值](issues/04-evaluation-truth.md)  
   形成六层指标、双人独立建真值与仲裁、项目谱系隔离、公开／真实数据分账及分层报告协议；没有实测基线或生产阈值。  
   [完整协议](../../.worktrees/04-evaluation-truth/.scratch/aidc-review-list-agent/assets/research/04-evaluation-truth.md)

## 5. 决策票状态与阻塞关系

### 当前 frontier：可直接推进

- [首个端到端验证切片是什么](issues/05-first-slice.md)：所有研究前置已解决；**默认下一票**。
- [真实项目评测数据与授权是否可用](issues/06-evaluation-data-access.md)：无阻塞，需要用户回答数据与授权现状。
- [真实项目的数据安全与部署边界是什么](issues/07-security-deployment.md)：无阻塞，需要用户区分硬约束与偏好。

### 仍被阻塞

- [审查工作台如何支持专业复核](issues/08-review-workbench.md)：等待《首个端到端验证切片是什么》。
- [首版混合技术路线如何组合](issues/09-hybrid-route.md)：等待《首个端到端验证切片是什么》和《真实项目的数据安全与部署边界是什么》。
- [路线规格是否足以进入原型验证](issues/10-route-spec-gate.md)：等待首个切片、数据授权、部署边界、工作台原型和技术路线全部收口。

开放票均未认领。不要根据文件编号跳过用户明确指定的票；若用户没有指定，按 tracker 规则选择当前 frontier 中排在最前的《首个端到端验证切片是什么》。

## 6. 下一票的具体恢复步骤

恢复《首个端到端验证切片是什么》时：

1. 阅读 `AGENTS.md`、`GLOSSARY.md`、地图、本交接文件、该票及其四张研究票。
2. 在任何访谈或设计工作前，将该票 `Status: open` 改为 `Status: claimed`；主工作区保存并提交认领状态，避免并发会话重复处理。
3. 调用 `grilling` 和 `domain-modeling` 技能。该票是 HITL，代理不能代替用户回答。
4. 阅读四份完整研究资产，再围绕以下决策访谈：
   - 选择哪个强电或暖通 **图包**，其项目／子项、版次、实际设计深度和出图范围是什么；
   - 首批选择哪些有限检查，不把 11 项候选全部纳入；
   - 设备材料的类别、来源类型、数量口径、去重边界和排除项是什么；
   - 同时交付的 **审图问题单** 与 **设备材料清单** 如何共享证据但保持结论分离；
   - 专业工程师在哪些节点确认、驳回、修改或要求补件；
   - 没有合同／任务书、计算书或真值时，如何降级为内部一致性验证；
   - 用什么非数值完成标准判定可以进入原型，量化生产阈值仍留待基线实验。
5. 研究提出的候选方向是“目录／图签分段 → 一组系统图与平面图对账 → 页域设备材料提取与人工复核”。这只是候选建议，**不是已作出的切片决策**。
6. 访谈达成一致后，将答案写入该票 `## Answer`，把状态改为 `resolved`，并在地图 `Decisions so far` 添加一行 gist 与链接。
7. 检查是否产生新票或可从 `Not yet specified` 毕业的决策；提交主分支后再停止。本轮不得顺手解决其他 HITL 票。

## 7. 后续建议顺序

完成首个切片后，按依赖与用户选择推进：

1. 《真实项目评测数据与授权是否可用》；
2. 《真实项目的数据安全与部署边界是什么》；
3. 《审查工作台如何支持专业复核》——一次性原型，不实施生产系统；
4. 《首版混合技术路线如何组合》；
5. 《路线规格是否足以进入原型验证》。

如果用户指定其他已解锁票，以用户选择为准。若再次并行开展 AFK 研究或任务，为每个代理单独创建 `research/*` 或相应任务分支及 `.worktrees/` 下的本地 worktree；不要共享可写工作区。

## 8. 不得丢失的边界与风险

- “概要设计”是本项目工作称谓，不默认是法定设计阶段；实际深度以合同、任务书、适用规定和图包证据为准。
- 公开六卷不是生产真值集，也不是华为设计规范；300 页中只有 41 页做了语义人工抽样，其余为机械扫描与缩略图巡查。
- 暖通动力物理页 37 的目录／图签图号矛盾已复核，但只能作为待工程师确认的问题样例，不能擅自改号。
- 多模态模型、OCR、确定性解析和混合路线均未在本项目图纸上完成实测，不能宣称某路线已经胜出。
- 当前没有真实项目授权数据、双人标注结果或系统基线；不能宣称生产可用、跨项目泛化、成本节约或自动合规。
- 部分标准只取得公告或受限扫描件；规则编码前需要双人核读，项目执行前还需复查版本、地方规则和供电条件。
- 关键结论必须携带 **证据链** 与 **检查覆盖范围**；“未检查”“无法判断”“不适用”和“已检查未确认问题”不得混为“通过”。
- 首阶段不做施工级 **工程量清单（BOQ）**、计价、招标、自动签审或六专业大而全深审。

## 9. 恢复检查命令

```bash
cd /home/hengyi/project/explore/3D
git status --short --branch
git worktree list
git log --oneline --decorate -8
for d in .worktrees/*; do git -C "$d" status --short --branch; done
```

若发现未提交变更、worktree 缺失或分支位置与本文不符，先保留现场并核查，不重置、不清理、不强制覆盖。恢复后以实际 Git 状态和地图 frontier 为准。
