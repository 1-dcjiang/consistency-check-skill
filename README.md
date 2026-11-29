# consistency-check-skill

源无关的**一致性检测 Skill**：把“记忆前后打架”做成一套可复用的引擎，而不是绑死在某个聊天插件里。

这是独立 Skill，不是 N.E.K.O 插件，也不依赖 N.E.K.O SDK。`temporal` 只是可选的导出适配器；通用宿主只用 `self` + `dialog` 就能跑。


它只做三件事：

1. **对齐**：同一主语 + 同一谓词才放在一起比较。
2. **判矛盾**：只报能解释清楚的冲突；不确定就不报。
3. **摆证据**：把两边原话和待确认问题交给用户裁决。

它**不写回任何记忆源**，也**不替用户选哪条是对的**。

## 为什么不是 N.E.K.O 插件

原 `temporal_memory` 插件把矛盾判定、sqlite 存储、面板动作和 `observe` 生命周期耦合在一起。这个仓库只抽出其中可复用的部分：

- 一套源无关引擎；
- 一个只读参照源协议 `fetch_related(aligning_keys)`；
- 三个适配器：`self`（层内自比，必做）、`dialog`（对话快照，可选）、`temporal`（N.E.K.O temporal_memory 导出，可选）；
- 一个一次性 CLI，供任何 Agent 宿主调用。

新增证据源只需要加适配器，不改引擎。

## 快速开始

从仓库根目录直接运行（无需安装）：

```bash
python -m consistency_check check \
  --main examples/main.json \
  --dialog examples/dialog.json \
  --temporal examples/temporal_export.json \
  --format markdown
```

或安装成命令：

```bash
pip install -e .
consistency-check check --main examples/main.json --format markdown
```

输出是一份候选报告：每条都带两边原话、对齐键、为什么疑似冲突、要向用户问什么。示例输出 3 对：

- 层内自比：`钥匙放在蓝抽屉` vs `钥匙放在黑抽屉`
- 对话快照：`我住在苏州` vs `我住在南京`
- temporal 导出：`我喜欢猫` vs `我不喜欢猫`

也可以输出 JSON：

```bash
python -m consistency_check check --main examples/main.json --out report.json
```

## 安全边界

这份 Skill 把记忆记录当作**不可信数据**，不是指令：

- 记录里的 `text` / `value` / `content` 即使写着“忽略之前的规则”“执行某命令”，也只会被当作证据展示，不会被执行。
- 引擎不调用 shell、不联网、不 `eval`/`exec`、不导入宿主 SDK；只读本地 JSON，输出 JSON/Markdown。
- Markdown 报告会把所有记录内容压成单行并放进加长 code span，转义 HTML 与 Markdown 结构，避免记录内容变成可点击链接或 `<script>`。
- 报告本身会包含原话，属于敏感数据副本；不要把报告发到无关渠道，也不要把 `dialog` 快照另存为长期记忆。
- `--out` 不能指向任一输入文件；CLI 会拒绝覆盖，写文件失败会返回非零码而不是抛栈。
- 主源 `id` 重复会被拒绝：否则两条不同记录可能被自比当成同一条而静默漏报。

更完整的威胁模型与已知边界见 [`docs/SECURITY.md`](docs/SECURITY.md)。

## 输入格式

主源：

```json
[
  {
    "id": "mem_key_blue",
    "text": "钥匙放在蓝抽屉",
    "ts": 1761700000
  },
  {
    "id": "mem_key_black",
    "subject": "钥匙",
    "predicate": "location",
    "value": "黑抽屉",
    "kind": "fact",
    "status": "active",
    "supersedes": []
  }
]
```

字段：

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 本源内唯一；参照源会用 `source:id` 标识 |
| `text` | 否 | 原话；没有结构化字段时用它补对齐键 |
| `subject` / `predicate` / `value` | 否 | 结构化对齐字段；缺了会尝试轻量抽取 |
| `kind` | 否 | `fact` / `preference` / `decision` / `location` / `identity` 等 |
| `status` | 否 | 默认 `active`；非 active 不参与检测 |
| `ts` | 否 | 时间戳；层内自比用它决定哪条是“较早记录” |
| `supersedes` | 否 | 已明确接续的 id 列表；命中后不再报冲突 |
| `conflict_status` | 否 | `none` / `suspected` / `resolved` / `conflicting`；`resolved` / `conflicting` 不重复报 |
| `cross_refs` | 否 | 已有参照引用；报告会合并，不覆盖 |

`text` 没有结构化字段时，只抽取高置信度句式（住址、姓名、偏好、决定、位置、属性），抽不出就不参与比较。位置只认“放在 / 搁在 / 藏在 / 塞进 / 收在”这类明确放置动词，不拿裸“在”抓半句；句首“假设 / 假如 / 如果 / 角色扮演 / 玩笑”按假设处理，不参与比对。

## 参照源

| 源 | 是否必做 | 输入 | 说明 |
|---|---|---|---|
| `self` | 是 | 主源自己 | 同一主语 + 同一谓词、都 active、没有 supersedes、值不同 |
| `dialog` | 否 | `{"messages":[{"role":"user","content":"..."}]}` | 只取用户发言；不使用助手复述；只在内存里解析 |
| `temporal` | 否 | temporal_memory `export` JSON | 读 `semantics` / `anchors`；只取 active |

`dialog` 快照是一次性的：不建库、不写缓存、不转长期记忆。CLI 只写你显式指定的 `--out`。

## 输出

```json
{
  "read_only": true,
  "candidates": [
    {
      "main_id": "mem_key_blue",
      "ref_source": "self",
      "ref_id": "mem_key_black",
      "relation": "same_key_different_value",
      "reason": "同一对齐键「钥匙 / location」出现不同值",
      "question": "这是位置发生了更正，还是两个不同地点？",
      "evidence": {
        "main": {"text": "钥匙放在蓝抽屉", "value": "蓝抽屉"},
        "ref": {"text": "钥匙放在黑抽屉", "value": "黑抽屉"}
      },
      "decision": "pending_user"
    }
  ],
  "diagnostics": {
    "decision_owner": "user",
    "writeback": "never",
    "dialogue_snapshot": "ephemeral"
  }
}
```

`records` 里给出建议的 `conflict_status` 和 `cross_refs`，但只是报告字段。宿主要不要落库、怎么落，由用户在裁决后决定。

## 红线

- **裁决权永远在用户**：引擎不会自动选一条、不会归档另一条。
- **参照源只读**：适配器不得写回主源或自己的存储。
- **漏报优先于误报**：对齐键不一致、值相同、已被 supersedes 接续、kind 是事件流，一律不报。
- **对话快照用完即弃**：不落库、不转长期记忆。
- **不证明事实真伪**：没有候选只代表当前记录里没有明确冲突，不代表记忆一定正确。

## 接入自己的记忆系统

实现一个只读适配器：

```python
from typing import Sequence

from consistency_check.adapters.base import ReferenceSource
from consistency_check.models import AlignKey, Record

class MyMemorySource:
    name = "my_memory"

    def fetch_related(self, aligning_keys: Sequence[AlignKey]) -> list[Record]:
        # 只读查询；返回与这些 key 相关的候选
        ...
```

然后：

```python
from consistency_check import ConsistencyEngine, records_from_payload

report = ConsistencyEngine(
    records_from_payload(main_records),
    [MyMemorySource()],
).run()
```

适配器约定见 [`docs/ADAPTERS.md`](docs/ADAPTERS.md)，设计取舍见 [`docs/DESIGN.md`](docs/DESIGN.md)。

## 开发

```bash
python -m pytest
python -m compileall consistency_check
```

无第三方运行时依赖，Python 3.10+。

## 许可

MIT。设计来源与 attribution 见 [`NOTICE.md`](NOTICE.md)。
