# AIDC 审图与清单 Agent：交接与重启规划

> 交接日期：2026-12-06；最近更新：2026-12-08（票 11 符号路线泛化收口）  
> 当前状态：**开发页 5–10、12–15、17–22 上多设备、多页型已跑通现有流水线到 1468 条待确认图元候选（UPS 440、断路器 860、变压器 82、发电机 86）与 22179 条关系观察；人工门均未通过；锁定集、双人真值、真实项目未碰**
> 主工作区：`/home/user/project/explore/3D`（2026-12-08 从 `/home/hengyi/...` 迁移到本服务器，worktree 已用 `git worktree repair` 修好）  
> 主分支：`main`；远端 `origin=git@github.com:print-hell0world/aidc-review.git`（私有，SSH），已推送  
> 最近主分支提交：以 `git log -1` 为准；票 11、12 的提交见 [commander-decisions.md 决定 6、7](commander-decisions.md)。

## 1. 一句话恢复入口

在新会话中提供以下指令即可恢复：

> 继续 Wayfinder 地图 `.scratch/aidc-review-list-agent/map.md`。先读同目录 `HANDOFF.md`、根目录 `AGENTS.md` 和 `GLOSSARY.md`，按地图 frontier 和指挥分派选择下一票；审图与清单 bot 是指挥，开发 agent 负责方案与实现。owner 休息期间，指挥获授权对必须拍板的问题当场决定：开发 agent 用 `grilling` 形成问题清单直接报指挥，不自行决定、不等 owner。指挥的每个决定记入 `.scratch/aidc-review-list-agent/commander-decisions.md`，包含时间、问题、决定、owner 既有意图依据和所涉提交号，并随相关提交入库；owner 回来后逐条复查。每个会话只解决一票（研究票例外）。

地图是规范入口：[AIDC 审图与清单 Agent 路线探索](map.md)。路线规格已经收口，当前处于**公开语料轻量化原型阶段**，不是生产系统实施阶段。

## 2. 当前目的地与暂停点

目的地是形成可进入原型验证的《AIDC 概要设计审图与清单 Agent 路线规格》，锁定：

- 首个端到端验证切片；
- 混合技术路线；
- 专业工程师复核工作流；
- 分层评测与人工真值协议；
- 真实项目数据和部署关卡；
- 未决风险及停止条件。

四项 AFK 研究和《首个端到端验证切片是什么》均已完成并登记到主分支。owner 休息期间，后续 HITL 问题由开发 agent 先形成方案与问题清单并直接报指挥，由指挥在授权范围内决定并登记；开发 agent 不自行决定、不等待 owner。

## 2.1 原型阶段交接（2026-12-07）

### 怎么跑

- 先读根目录 `README.md` 和 `.scratch/aidc-review-list-agent/spec.md`；启动统一使用 `uv run python -m aidc_review <command>`。
- `prepare`：冻结文件哈希、页面几何、页面职责和轮次；`run`：原生／OCR／GLM 三路并行；`assemble`：三层结果与指纹；`check`：目录、边界、对账和资料不足；`serve`：本地工作台。
- `title-region` 与 `title-integrate`：图签区 DPI／旋转对照及字段并入；`system-region`：页 17、22 的设备区对照；`round8-labels`：候选框与固定明细块的最后一轮设备标签实验。
- `equipment-integrate`：只复用 round 8 已保存结果，生成四个实体与四条待确认清单，不发起读图；输出在 `/tmp/opencode/aidc-prototype-runs/practice-three-routes/round-8-equipment/`，再用 `serve` 打开工作台。
- 运行资产默认在 `/tmp/opencode/aidc-prototype-runs/`、`/tmp/opencode/aidc-title-region-2026-12-07/`、`/tmp/opencode/aidc-system-region-2026-12-07/` 和 `/tmp/opencode/aidc-round8-2026-12-07/`；PDF、密钥、baseURL 和大型图像不入库。
- GLM 凭据只由临时启动器从授权配置读取并注入进程环境，不写日志或报告；不要把临时启动器当成仓库外的长期秘密存储。

### 做到哪

- 规格已收口，第 1–5 步原型已实现；三路观察、三层 JSON、坐标与指纹、确定性规则、三栏工作台、人工门、审计和导出均已实现。
- 四张练习页图签四字段均读对，目录—图签检查全部 `satisfied`，字段与证据已进入 `result.json`。
- round 8 已完成：固定明细块在 288／360dpi 读对四个目标标签和 3150kVA，OCR 候选小块中 OCR 与 GLM 均读对目标文字；OCR 证据正确，GLM 无有效 bbox。整系统区无候选和低 DPI 误读均保留，之后停止新增设备标签轮次。
- 四个标签已形成四个实体和四条候选清单并进入工作台，所有条目及四个人工门均为 `pending`；只限练习页与已读对标签，不扩展为完整清单能力。
- 当前练习仍不是生产可用或跨项目泛化证据，真实项目关卡保持关闭。

### 下一步

- 见 2.2 节：符号路线已泛化到开发页全部页型；下一步是用图例符号作模板给平面页的簇命名，以及按 owner 安排做人工确认。
- 第 6 步等 owner 安排两位工程师独立建真值、仲裁及首次正式运行签字人；不要自行启动锁定集。
- 真实项目接入前的安全与部署边界由 owner 回来后决定；指挥决定继续追加到 `commander-decisions.md`。

## 2.2 符号路线泛化交接（2026-12-08）

### 12-07 下午做了什么

- 写出 UPS 图元双路线：R1 矢量外框＋内部闭合图形（`symbols.py`），R2 页 17 参考图元模板匹配，R3 只对 R1 失败页调 GLM（`symbols-fallback`）。`symbol_report.py` 生成对比表与抽查表。
- 指挥抽查 40 个 R2 框全部包住 `UPS/600kVA` 图元；R3 的 21 条候选无 bbox；页 19 两路 0/0 被判为"裁错区域，非真阴性"。抽查结果已入库（`symbol-spot-check-2026-12-07.csv`、摘要）。
- 写出 `relations.py`：长线观察与桥架材料观察，固定不生成设备候选。这 7 个提交当时没有文档，本次的 code-review 结论记在票 11 的 Comments。

### 12-08 服务器迁移与收口（票 11）

- 仓库从 `/home/hengyi/project/explore/3D` 迁到 `/home/user/project/explore/3D`；`.git/worktrees/*/gitdir` 仍指旧路径，用 `git worktree repair` 修好，没有 prune。旧机器 `/tmp/opencode` 下的运行产物已不在，本机只剩 `.runs/review-2026-12-07/`（源图、round-7／round-8-equipment、图签／系统区实验）。
- 远端 `origin` 已建并推送；提交身份沿用仓库级 `OpenCode Agent`；gh 未登录，不开 PR。
- owner 2026-12-08 改方向为"泛化优先、验证后置"：不做逐框目视核对，把符号路线扩到更多设备类型与页型，验收线是开发页上多设备、多页型跑通现有流水线到工作台人工门（决定 6）。
- 修了三处会阻碍复验的问题：R2 的 `TM_CCORR_NORMED`＋0.60 阈值在大白底上产生 23M 候选导致页 19 超时（恢复 `TM_CCOEFF_NORMED`＋局部极大值）；R1 的区域过滤把 pt 与 px 直接比较导致旧表 R1 偏低（修复后 17–22 两路逐页相等）；`relations.py` 写死 `/tmp/opencode` 路径且长线坐标在旋转 90° 的平面页上错位（改 output-dir、`native_evidence`）。
- 新增：`DEVELOPMENT_PAGES` 与 `prepare --mode development`；复合图元簇发现；`symbols --pages/--region`；`native_material_text` 观察；`symbols-integrate`；`showcase`。测试从 27 个增加到 50 个（票 12 后）。
- 运行产物（均在本机 `.runs/review-2026-12-07/`，不入库）：`symbols/round-2`（固定区域）、`symbols/round-2-full`（17–22 整页）、`symbols/plan-round-1`（平面页整页）、`symbols-auto-page/round-2`（页 19）、`relations/round-1`、`runs/development-symbols/round-1`（三路）与 `round-1-symbols`（整合后，result SHA-256 见 README）、`showcase/`。
- 数量与结论边界见 [符号路线泛化数量表](assets/symbol-route-2026-12-08.md)、[关系观察数量表](assets/relations-observations-2026-12-08.md) 和 [票 11](issues/11-symbol-route-consolidation.md)。R3 本次未运行（无密钥）。

### 下一步（与 prototype-status 同步）

见 2.3 节：票 12 已给变压器、发电机、断路器命名；下一步是平面页轮廓块的命名（图例符号作模板）、`GYCT-` 规格的字形映射、人工确认。

## 2.3 票 12：给设备图元命名（2026-12-08/09）

- 决定 7：继续命名设备图元，验证仍后置；R3 这台机器没有密钥，不做。
- 图面依据：变压器＝上下相切的两个 6.6pt 贝塞尔圆（上圆内 Δ，下圆内 Y），旁有 `MLVR…-TR…`／`3150kVA`；发电机＝页 22 顶部"第13组柴油发电机(9用1备)"的双层多边形环内含 `1800kW`；断路器＝导线上的"×"记号，旁有 `KB1/KB2`、`KA1/KA2`、`QF…/AF…` 代码。
- 方法：R1 矢量形状特征（圆对／环内环／×）＋R2 第二路（ups／transformer／generator 用参考图元模板；breaker 用组框 360dpi OCR 的相邻代码）；两路命中才成实体，只有一路的留观察层。`symbols --specs`、`symbols-integrate` 已支持四类。
- 数量：系统图页 17–22 变压器 18/18/8/18/16/10（R1 与组框数逐页相等，round 8 的 4 个标签都被读到），发电机 17/17/8/18/16/10，断路器"×"297/297/135/297/270/162（组内 13／组，约 75% 读到代码）；平面页三类图元两路一致为 0（以轮廓块表示）。`round-1-named-glyphs`：1468 实体／1468 `pending` 候选，32526 条观察，四门 pending。展示包 17 张裁图。
- 桥架材料观察以原生文本层为主：已做（按行合并、取可读前缀：`GYCT-` 518、`UPS` 374）；`GYCT-` 后的规格是无映射字体，读不出。
- 运行纪律：Orca 守护进程多次被内核 OOM 连带杀掉，根因是并行重任务打满 15 GB；此后重任务一律串行，用 `systemd-run --user --property=MemoryMax=10G` 跑（它不在 Orca 终端作用域里），短命令查看；页 9 的内存峰值已从 >10 GB 降到 7.9 GB（修复重复取矢量列表、OCR 懒加载、模板分带）。
- 运行产物（`.runs/review-2026-12-07/`）：`symbols/round-3-full`（17–22 四类）、`symbols/plan-round-2`（平面页四类）、`relations/round-2`（按行原生材料）、`runs/development-symbols/round-1-named-glyphs`、`showcase/`。

### 下一步

1. 平面页的设备以轮廓块（票 11 的簇，如 170×280×8、260×90×100）表示：用图例符号作模板给这些簇命名，是下一步。
2. `GYCT-`／`UPS` 后的桥架规格文字是 AutoCAD 无映射字体，要读规格需字形映射或人工。
3. 1468 条候选与 4 个 round 8 变压器候选都在工作台等人工门；相邻 OCR 文字只是旁证。
4. 第 6 步、锁定集、真实项目仍等 owner 安排，不以开发页结果替代。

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
- 2026-12-08 起远端 `origin=git@github.com:print-hell0world/aidc-review.git`（私有）已建并推送 `main`；研究分支与 `prototype/08-review-workbench` 未推送；gh 未登录，不开 PR。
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

其他研究分支使用相同路径规则。不要因 `/tmp/opencode` 被清理而认为研究丢失；临时 PDF 和渲染图不是交接依赖，研究报告记录了原始 URL、哈希与复核命令。2026-12-08 迁移后，`/tmp/opencode` 产物已不在本机，本机运行产物只在 `.runs/review-2026-12-07/`。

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

2026-12-08：票 01–10 全部 `resolved`；票 11（[UPS 符号双路线与母线—桥架关系观察如何收口](issues/11-symbol-route-consolidation.md)，决定 6）与票 12（[给设备图元命名](issues/12-name-equipment-glyphs.md)，决定 7）均已 `resolved`。

- 不要仅因恢复交接就自动启动任何读图运行；第 6 步双人真值、仲裁、锁定集与真实项目关卡仍等 owner。
- 新的泛化工作（给平面页的簇命名、图例符号作模板）需要指挥另开票并登记决定；开发 agent 不自行扩展范围。
- 开放票均未认领。不要根据文件编号跳过指挥明确指定的票；若指挥没有指定，先向指挥确认 frontier。

## 6. 后续决策票的具体恢复步骤

1. 阅读 `AGENTS.md`、`GLOSSARY.md`、地图、本交接文件、被分派的票及其关联资产。
2. 在任何设计、访谈准备或实现工作前，将该票 `Status: open` 改为 `Status: claimed`；主工作区保存并提交认领状态，避免并发会话重复处理。
3. 按票的 `Type` 调用相应技能，并按需调用 `domain-modeling`。HITL 票仍用 `grilling` 形成完整问题清单，但**提问对象是指挥（审图与清单 bot），不是 owner**。
4. 开发 agent 先提出方案、推荐理由、实现影响和需要决定的问题，报指挥审核；指挥转成大白话并转达 owner。开发 agent 不直接向 owner 提问并等待，也不代替指挥或 owner 回答。
5. 指挥返回 owner 的决定后，开发 agent 将决定写入该票 `## Answer`，把状态改为 `resolved`，并在地图 `Decisions so far` 添加一行 gist 与链接。
6. 检查是否产生新票或可从 `Not yet specified` 毕业的决策；提交主分支后再停止。本轮不得顺手解决其他 HITL 票。
7. 若决定尚不足以安全实施，开发 agent 把保留意见、冲突和建议改法报指挥，由指挥决定是否改票；不得擅自修改已确认决策。

## 7. 后续建议顺序

按依赖与指挥分派推进（2026-12-08 更新）：

1. 票 11 已完成：符号路线泛化到开发页全部页型并进入三层 JSON 与工作台。
2. 下一步候选（需指挥开票）：图例符号作模板给平面页簇命名；桥架材料观察改用原生文本层；R3 在有密钥时按决定 6 的边界补跑。
3. 第 6 步双人真值、仲裁、锁定集与真实项目关卡仍等 owner 安排。

如果指挥指定其他票，以指挥分派为准。若再次并行开展 AFK 研究或任务，为每个代理单独创建 `research/*` 或相应任务分支及 `.worktrees/` 下的本地 worktree；不要共享可写工作区。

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
cd /home/user/project/explore/3D
git status --short --branch
git worktree list   # 五个 .worktrees/* 应不再显示 prunable；若显示，用 git worktree repair .worktrees/<name> 修，不要 prune
git worktree list
git log --oneline --decorate -8
for d in .worktrees/*; do git -C "$d" status --short --branch; done
```

若发现未提交变更、worktree 缺失或分支位置与本文不符，先保留现场并核查，不重置、不清理、不强制覆盖。恢复后以实际 Git 状态和地图 frontier 为准。
