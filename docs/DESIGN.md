# 设计说明

## 目标

把“跨层矛盾检测”从 N.E.K.O 插件里抽出来，做成**源无关的一致性检测引擎**，同时保留一个可选适配器接回 temporal_memory 原话层。

输入固定为：

```
主源（登记层记录）+ 0..N 个参照源
```

流程固定为：

```
对齐 -> 判矛盾 -> 摆证据请用户裁决
```

参照源一律只读。引擎不创建、不修改、不删除任何记忆。

## 为什么不复用插件的存储层

`temporal_memory` 的 `MemoryStore` 是插件私有 sqlite：`anchors`、`semantics`、`conflict_group`、`revisions`、`working_window`、按角色分库，都和宿主生命周期绑定。通用 Skill 如果依赖它，就会重新变成“NEKO 插件”。

因此：

- 保留可复用的判定思想：同一对象/同一模板不同值、偏好极性相反、冲突先待确认、用户选一条；
- 不保留：sqlite schema、面板动作、`observe`/`remember` 生命周期、角色库、撤销台账；
- 通用 Skill 的“登记层”由宿主提供，引擎只读。

## 对齐

`AlignKey = (subject, predicate)`，归一化后精确相等才比较。

- `钥匙 / location` vs `钥匙 / location`：可比。
- `钥匙 / location` vs `备用钥匙 / location`：不可比（subject 不同）。
- `我 / preference` vs `我 / residence`：不可比（predicate 不同）。

这是保守设计：宁可漏掉“语义相近但表述不同”的矛盾，也不把两个不同对象硬凑成冲突。

## 判矛盾

只报四类能解释清楚的情况：

1. **同一对齐键 + 不同值**：事实、决定、地点、身份、属性。
2. **同一偏好对象 + 相反极性**：喜欢 / 不喜欢、讨厌。
3. 已被 `supersedes` 明确接续的：不报。
4. 事件流（event / hypothesis）不报：两次旅行、两次报错不是矛盾。

文本级假设/角色扮演也按 `hypothesis` 处理：句首“假设 / 假如 / 如果 / 角色扮演 / 玩笑”或明确的 `roleplay` 标记不进入事实比对。位置抽取只认“放在 / 搁在 / 藏在 / 塞进 / 收在”这类明确放置动词，不用裸“在”抓整段子句，避免“我在家学习”和“我在家写论文”被误报成地点冲突。

值形状差异太大（日期 vs 地点、长句 vs 短词）时不报，避免把不同对象当成同一对象。

## 参照源

| 源 | 阶段 | 说明 |
|---|---|---|
| `self` | P0，必做 | 主源自己跟自己比；零依赖 |
| `dialog` | P2，可选 | 最近对话快照；只取用户发言；内存解析，用完即弃 |
| `temporal` | P1，可选 | 读 temporal_memory export 的 `semantics` / `anchors`；只取 active |

新增源只实现：

```python
fetch_related(aligning_keys) -> list[Record]
```

引擎不关心源的存储形式。

## 字段

主源记录建议字段：

| 字段 | 作用 |
|---|---|
| `id` | 记录标识 |
| `text` | 原话 |
| `subject` / `predicate` / `value` | 对齐与比较 |
| `kind` | 判定分级 |
| `status` | 只有 active 参与 |
| `ts` | 层内自比决定“较早记录” |
| `supersedes` | 已明确接续，抑制冲突 |
| `conflict_status` | `none` / `suspected` / `resolved` / `conflicting` |
| `cross_refs` | 指向参照源记录，每项带 `source` |

报告里的 `conflict_status` 和 `cross_refs` 是**建议值**，不是写回。

## 红线

- **裁决权在用户**：引擎只输出 `pending_user`，不自动选一条。
- **参照源只读**：适配器不得写回主源或自身存储。
- **漏报优先于误报**：不确定就不报。
- **对话快照用完即弃**：不落库、不转长期记忆。
- **不证明事实真伪**：没有候选 ≠ 事实正确。

## 阶段

| 阶段 | 内容 | 状态 |
|---|---|---|
| P0 | 引擎 + `self` 层内自比 + CLI + 报告 | 本仓库 v0.1.x |
| P1 | `temporal` 适配器（读 export，不依赖插件） | 本仓库 v0.1.x |
| P2 | `dialog` 快照适配器 | 本仓库 v0.1.x |
| 后续 | 更多源适配器（文件、工单、日历等） | 只加适配器，不改引擎 |

## 与开发计划 A1888 的对应

- “主源 + 0..N 参照源、统一 `fetch_related`、只读、对齐→判矛盾→摆证据”：已实现。
- “层内自比必做、对话快照可选、temporal 只替换原话层”：已实现。
- “统一 `cross_refs` / `conflict_status`”：已输出建议字段。
- “31 项测试用例”：见 `tests/test_engine.py`，覆盖层内冲突、无冲突、supersedes、偏好极性、偏好对象区分、假设/角色扮演隔离、地点规则、对话快照、无快照、temporal、快照不落盘、源故障隔离。
- “引擎不动、只加适配器”：`ReferenceSource` 协议 + 注册式 `sources` 列表。
