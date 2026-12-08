# 给设备图元命名：变压器、发电机、断路器如何成为图元候选

Type: prototype
Label: wayfinder:prototype
Status: claimed
Blocked by: 11
Parent: [AIDC 审图与清单 Agent 路线探索](../map.md)
Depends on: [UPS 符号双路线与母线—桥架关系观察如何收口](11-symbol-route-consolidation.md)
Specification: [AIDC 概要设计审图与清单 Agent 路线规格](../spec.md)
Commander decision: [决定 7](../commander-decisions.md)

## Question

目前有名有姓的设备图元只有 UPS。owner 要求的泛化范围里还有变压器、发电机、断路器：这三类在开发页上确实存在的，能否像 UPS 一样被识别成设备图元候选——走 R1 矢量形状特征＋R2 第二路（渲染模板或相邻文字）双路印证 → 实体 → `pending` 候选，口径不变（候选、未核对、两路相等不是真值）？某一类在开发页上确实没有的，用图面证据说明并记录，不硬凑。页 17／22 上 round 8 已读对的 4 个变压器标签是天然对照。桥架材料观察改以原生文本层为主是否值得一并做？

指挥 2026-12-08 决定：继续命名设备图元，验证仍后置；R3 不找密钥、不做。

## Answer

（进行中。）

## Comments

- 2026-12-08：开票。图面核对（开发页）：页 17 的 260×90 簇裁图里，变压器是上下两个相切的贝塞尔圆（上圆内有 Δ 三角，下圆内有 Y 与接地点），旁边 KB1／KB2 是导线上的"×"小记号；页 22 顶部"第13组柴油发电机(9用1备)"的发电机是双层多边形环（内含 1800kW 文字）。
