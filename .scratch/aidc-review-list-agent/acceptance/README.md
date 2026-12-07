# 限定验收包

本包用于两位工程师独立建真值、仲裁、客户方人类签字和后续锁定集运行。**创建本包时没有执行锁定集读图。**

## 先读顺序

1. `00-owner-one-page.md`：角色、时间估算与开工顺序。
2. `01-annotator-guide.md`：独立性、坐标、数量口径、状态字典和七页任务。
3. `templates/`：空白真值、目录索引、页 26、仲裁与轮次模板。
4. `03-signer-checklist.md`：运行前后检查与签字栏。
5. `02-locked-run-process.md`：隔离会话、白名单、轮次编号、全部轮次报告与停止规则。

## 文件清单

- `00-owner-one-page.md`：owner 开工单。
- `01-annotator-guide.md`：双人独立真值标注指南。
- `02-locked-run-process.md`：锁定集正式运行流程。
- `03-signer-checklist.md`：签字人运行前后检查。
- `04-round-report-template.md`：分层指标与全轮次报告模板。
- `templates/object-truth-template.csv`：七页对象级真值模板，按对象增行。
- `templates/page-review-template.csv`：七页页面级审查模板。
- `templates/directory-index-template.csv`：物理页 2–24 共 23 行目录—图签模板。
- `templates/page26-title-template.json`：页 26 图签与边界模板。
- `templates/arbitration-comparison-template.csv`：A/B 对照、分歧、裁定理由表。
- `templates/adjudication-log-template.json`：原始提交、独立性检查、仲裁和冻结版本日志。
- `templates/session-input-manifest-template.json`：隔离会话输入白名单与禁止访问项。
- `templates/round-ledger-template.csv`：所有轮次结果与签字索引。
- `scripts/start_locked_round.py`：只生成启动计划和白名单；默认 dry-run，不渲染、不调用模型。
- `scripts/validate_package.py`：静态检查包结构。

## 不要直接运行读图命令

先完成双人真值与仲裁，再由客户方人类签字人确认输入和日志。任何脚本都不能代替独立会话、人工真值或运行前后签字。

静态验证本包可执行：

```bash
python3 .scratch/aidc-review-list-agent/acceptance/scripts/validate_package.py
```
