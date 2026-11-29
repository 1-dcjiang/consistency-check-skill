# Changelog

## 0.1.3

规则正确性修复（参考 temporal_memory v0.7.0 深审报告，只取通用引擎同构问题）：

- 位置抽取只认明确放置动词（放在 / 搁在 / 藏在 / 摆在 / 挂在 / 塞进 / 收在 / 存放在 / 锁在），不再用裸“在”把“我在家学习 Python”抽成地点。
- 新增保守的假设/角色扮演识别：句首或标点后的“假设 / 假如 / 如果 / 角色扮演 / 玩笑”、明确的 `roleplay` 标记按 `hypothesis` 处理；对话快照和 temporal 适配器入口直接跳过，主源由 `enrich_record` 标记后不参与比对。
- 带尾随条件的真实事实不被整句丢弃，例如“我对花生过敏，如果我在外面吃饭请提醒我”。
- 补偏好对象回归：不同对象（咖啡 / 茶）不报，同对象相反极性才报，确认不是只比正负号。
- 31 项测试；文档与示例同步改为“钥匙放在蓝抽屉”。

## 0.1.2

安全审计修复：

- Markdown 报告把记录原文统一转义并放进 code span，阻止 HTML / 假标题 / `javascript:` 链接注入。
- 主源重复 `id` 直接拒绝，避免层内自比把两条冲突记录当成同一条而静默漏报。
- `--out` 拒绝覆盖任一输入文件；报告写失败返回非零码而不是抛栈。
- 单个输入 JSON 默认 64 MiB 上限（`--max-input-bytes` 可调，`0` 不限）。
- 畸形 `supersedes` / `tags` / `ts` / `cross_refs` 与 temporal 导出字段不再导致崩溃。
- SKILL / README 明确记录内容是不可信数据；新增 `docs/SECURITY.md` 威胁模型。
- CI 权限保持 `contents: read`；checkout / setup-python 固定 commit SHA，pytest / ruff 固定版本。
- 22 项测试。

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
