# 适配器约定

## 接口

```python
from typing import Sequence
from consistency_check.models import AlignKey, Record

class ReferenceSource(Protocol):
    name: str

    def fetch_related(self, aligning_keys: Sequence[AlignKey]) -> list[Record]:
        ...
```

规则：

1. **只读**：不得写回主源，也不得写自己的持久化存储。
2. **只给候选**：不要在适配器里判断“哪条对”；判定和裁决都不属于适配器。
3. **source 短标识**：返回的 `Record.source` 必须是本源标识，例如 `self`、`dialog`、`temporal`、`ticket`。
4. **可失败**：一个源抛异常时引擎会记入 `source_errors` 并继续跑其它源；适配器不要把异常吞成空结果。
5. **不要返回无关记录**：只返回与 `aligning_keys` 相关的候选，减少误报和隐私暴露。

## 示例：只读工单源

```python
from typing import Sequence

from consistency_check.models import AlignKey, Record


class TicketSource:
    name = 'ticket'

    def __init__(self, db_path: str):
        self.db_path = db_path

    def fetch_related(self, aligning_keys: Sequence[AlignKey]) -> list[Record]:
        keys = {(key.subject, key.predicate) for key in aligning_keys}
        rows = self._read_only_query(keys)
        return [
            Record(
                id=str(row['id']),
                text=row['body'],
                subject=row['subject'],
                predicate=row['predicate'],
                value=row['value'],
                kind='fact',
                status='active',
                source=self.name,
            )
            for row in rows
        ]
```

## 示例：对话快照

```python
from consistency_check.adapters.dialog_source import DialogSnapshotSource

source = DialogSnapshotSource({
    'messages': [
        {'role': 'user', 'content': '我住在南京'},
        {'role': 'assistant', 'content': '你住在南京。'},
    ]
})
```

只采用 `role=user/用户` 的发言；助手复述不当作独立证据。快照只在内存里，不落库。

## 示例：temporal_memory export

```python
from consistency_check.adapters.temporal_source import TemporalSource

source = TemporalSource({
    'semantics': [
        {'id': 's1', 'content': '我不喜欢猫', 'kind': 'preference', 'status': 'active'},
    ],
    'anchors': [],
})
```

只取 `status=active`；`anchors` 里的 event 默认不会形成候选。

## 自测清单

- [ ] 同一 `AlignKey` 下两条 active、值不同、没有 supersedes → 应出候选。
- [ ] 值相同 → 不应出候选。
- [ ] 一条 `supersedes` 另一条 → 不应出候选。
- [ ] event/hypothesis → 不应出候选。
- [ ] 源抛异常 → 其它源仍出结果，`source_errors` 有记录。
- [ ] 跑完后参照源存储没有任何新写入。
