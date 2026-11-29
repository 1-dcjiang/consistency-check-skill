# Changelog

## 0.1.1

- 打包元数据改用 SPDX `license = "MIT"`，移除已弃用的 license classifier；构建不再产生 setuptools 警告。
- 对话快照要求明确标注 `role=user/用户`；角色缺失的消息不再被猜成用户发言。
- 14 项测试。

## 0.1.0

首个通用 Skill 版本。

- 源无关引擎：主源 + 0..N 只读参照源，对齐 → 判矛盾 → 摆证据。
- `self` 层内自比（必做，零依赖）。
- `dialog` 对话快照（可选，只读、内存解析、用完即弃）。
- `temporal` temporal_memory 导出适配器（可选，只取 active）。
- CLI：`python -m consistency_check check`，JSON / Markdown 报告。
- 报告输出建议字段 `conflict_status` / `cross_refs`；引擎不写回。
- 13 项测试覆盖层内冲突、无冲突、supersedes、偏好极性、对话快照、无快照、temporal、快照不落盘、源故障隔离、事件/未知 kind 跳过、已有 cross_refs 保留、报告裁决口径。
