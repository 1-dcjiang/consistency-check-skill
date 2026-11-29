"""对话历史快照适配器（可选，宿主提供才启用）。

快照只读、临时：本适配器在内存里解析，不建库、不写缓存、不转长期记忆。
只采用用户发言；助手复述和模型摘要不当作证据，避免把转述当成用户原话。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ..extract import enrich_record, is_hypothesis_text, record_from_text
from ..models import AlignKey, Record


class DialogSnapshotSource:
    name = 'dialog'

    def __init__(self, payload: Any) -> None:
        self._records = tuple(_parse(payload))

    def fetch_related(self, aligning_keys: Sequence[AlignKey]) -> list[Record]:
        keys = set(aligning_keys)
        return [record for record in self._records if record.key in keys]


def _parse(payload: Any) -> list[Record]:
    if isinstance(payload, Mapping):
        items = payload.get('messages') or payload.get('turns') or payload.get('records') or []
        if not items and any(key in payload for key in ('text', 'content', 'quote')):
            items = [payload]
    elif isinstance(payload, list):
        items = payload
    else:
        items = []
    out: list[Record] = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            continue
        role = str(item.get('role') or item.get('speaker') or '').strip().lower()
        # 对话快照必须明确标出用户发言；角色缺失时宁可不用，也不猜。
        if role not in {'user', '用户', 'human', '客户'}:
            continue
        raw_text = str(item.get('text') or item.get('content') or item.get('summary')
                       or item.get('quote') or '').strip()
        if is_hypothesis_text(raw_text):
            # 玩笑、假设、角色扮演不是用户登记的事实，不能当跨源证据。
            continue
        record = record_from_text(item, source='dialog', prefix='dialog', index=index)
        if record is None:
            # 已带结构化字段的记录不必依赖句式；补一次对齐检查。
            record = enrich_record(Record.from_mapping(item, source='dialog'))
            if not record.id:
                record.id = f'dialog:{index}'
            if record.key is None:
                continue
        out.append(record)
    return out
