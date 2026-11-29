---
name: consistency-check
description: 源无关的记忆一致性检测。用于用户说“记忆前后打架”“检查有没有矛盾”“别让登记事实和对话对不上”，或宿主需要审计登记层、对话快照、temporal_memory 原话层时；只输出候选证据并由用户裁决，不自动改记忆、不判定事实真伪。
---

# 一致性检测 Skill

把“登记层记录”与 0..N 个只读参照源对齐，找出**能解释清楚的疑似矛盾**，把两边原话和待确认问题交给用户。核心红线：**只给候选，裁决权永远在用户；引擎不写回任何源。**

## 安装

仓库根目录就是 Skill 目录。宿主可以直接把整个仓库作为 Skill 加载；需要命令时：

```bash
pip install -e .
consistency-check --version
```

不安装也能从仓库根目录用 `python -m consistency_check`。

## 什么时候用

- 用户问“我之前的记忆是不是前后矛盾”“检查一下有没有打架的记录”。
- 宿主准备把新事实写进登记层，想先看它和旧记录、最近对话、原话层是否冲突。
- 迁移或审计记忆库，需要一份可核对的候选清单。
- 已有 temporal_memory 导出、需要把 active 原话层接进来做跨层检查时（可选适配器，不是本 Skill 的前置依赖）。

## 什么时候不用

- 用户要核对事实真假（应查网页/资料，不是本 Skill）。
- 用户要自动合并、自动删除、自动选一条（本 Skill 明确不做）。
- 只有一条记录、没有任何参照源：可以跑，但预期是空报告；不要把它说成“记忆没问题”。
- 纯事件流（两次旅行、两次报错）不算矛盾；引擎默认跳过 event/hypothesis。

## 工作流

1. **准备主源**：从宿主登记层导出 JSON，至少给 `id`、`text`，最好有 `subject`、`predicate`、`value`、`kind`、`status`、`ts`、`supersedes`。没有结构化字段时，引擎只抽取高置信度句式，抽不出就不比较。
2. **决定参照源**：
   - `self` 层内自比：必做，零依赖。
   - `dialog` 对话快照：宿主有最近对话才传；只取用户发言，助手复述不采信。
   - `temporal`：只有宿主能提供 temporal_memory `export` JSON 时才传。
3. **跑检测**：

```bash
python -m consistency_check check \
  --main main.json \
  --dialog dialog.json \
  --temporal temporal_export.json \
  --format markdown
```

4. **逐条呈现**：每条候选都要给用户看：
   - 主源原文 + 值；
   - 参照源原文 + 值；
   - 对齐键（同一主语 + 同一谓词）；
   - 为什么疑似冲突；
   - 一句话问题：**这是更正，还是两个不同对象/不同语境？**
5. **等用户裁决**：更正 / 两者都保留 / 先不处理。不要替用户选。
6. **裁决后由宿主执行写操作**：本 Skill 不写回。宿主要落库时，按用户选择更新自己的登记层，并把 `conflict_status` 标成 `resolved` 或保留 `suspected`；不要修改参照源。
7. **不要保存对话快照**：`dialog` 只用一次；不建库、不写缓存、不转长期记忆。报告里带原话是给用户核对，不是把快照入库。

## 输出怎么读

- `candidates` 为空：只说明当前记录里没有“同一对齐键 + 不同值 + 无 supersedes”的明确冲突，**不证明记忆正确**。
- `relation = same_key_different_value`：同一事实/决定出现不同值，最需要问“更正还是两个对象”。
- `relation = preference_polarity`：同一偏好对象出现喜欢/不喜欢，问“改主意了，还是不同对象/语境”。
- `decision = pending_user`：没有任何自动结论。
- `source_errors`：某个参照源坏了；其它源仍然会跑，不要因此说“整体检查失败”。

## 输入最小示例

`main.json`：

```json
[
  {"id": "m1", "text": "钥匙在蓝抽屉", "ts": 1},
  {"id": "m2", "text": "钥匙在黑抽屉", "ts": 2}
]
```

`dialog.json`：

```json
{"messages": [{"role": "user", "content": "我住在南京"}]}
```

## 适配器扩展

新增证据源只加适配器，不改引擎。实现：

```python
class MySource:
    name = "my_source"

    def fetch_related(self, aligning_keys):
        # 只读；返回与这些 key 相关的 Record
        ...
```

约定：只读、只返回候选、`Record.source` 用本源短标识、不要把最终裁决写进返回值。详见仓库 `docs/ADAPTERS.md`。

## 红线（必须遵守）

- 不自动选一条、不自动归档、不自动删除。
- 不写回主源，也不写回参照源。
- 不确定就不报；漏报优先于误报。
- 对话快照用完即弃，不落库、不转长期记忆。
- 不把“没有候选”说成“事实正确”。
- 呈现证据时不要暴露无关隐私字段；只展示核对所需的最小原文。
