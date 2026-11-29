"""temporal_memory 导出适配器（可选，不依赖宿主或插件）。

只读 temporal_memory 的 export JSON（或同形结构的 dict），把语义条目
映射成通用记录。不导入插件、不导入 SDK，也不调用任何面板动作。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ..extract import enrich_record, is_hypothesis_text, record_from_text
from ..models import AlignKey, Record


class TemporalSource:
    name = 'temporal'

    def __init__(self, payload: Any) -> None:
        self._records = tuple(_parse(payload))

    def fetch_related(self, aligning_keys: Sequence[AlignKey]) -> list[Record]:
        keys = set(aligning_keys)
        return [record for record in self._records if record.key in keys]


def _as_items(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _parse(payload: Any) -> list[Record]:
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, Mapping):
        # temporal_memory export: semantics 是偏好/事实/决定，anchors 是事件。
        items = [*_as_items(payload.get('semantics')), *_as_items(payload.get('anchors'))]
    else:
        items = []
    out: list[Record] = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            continue
        if str(item.get('status') or 'active').lower() != 'active':
            continue
        if str(item.get('kind') or '').lower() == 'hypothesis':
            continue
        text = str(item.get('content') or item.get('summary') or item.get('quote') or '').strip()
        if not text or is_hypothesis_text(text):
            # 假设区/角色扮演不是事实证据；宁可少报，不拿玩笑去对登记层。
            continue
        record = record_from_text({**item, 'text': text},
                                  source='temporal', prefix='temporal', index=index)
        if record is None:
            record = enrich_record(Record.from_mapping({**item, 'text': text}, source='temporal'))
            if not record.id:
                record.id = f'temporal:{index}'
            if record.key is None:
                continue
        # temporal 的 kind 有时是 event/preference；保留原 kind 供判定分级。
        out.append(record)
    return out
