"""源无关的一致性检测数据模型。

引擎只认结构化记录，不认宿主 SDK。任何记忆系统只要能把记录映射成
``Record``，就能接入同一套对齐与矛盾判定。
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


def normalize_text(value: Any) -> str:
    """归一化用于比较的文本，不改变展示原文。"""
    text = unicodedata.normalize('NFKC', str(value or ''))
    text = text.replace('“', '"').replace('”', '"').replace('‘', "'").replace('’', "'")
    text = re.sub(r'\s+', ' ', text).strip()
    text = re.sub(r'[。！？!?；;，,、]+$', '', text)
    return text.casefold()


def normalize_key_part(value: Any) -> str:
    text = normalize_text(value)
    return re.sub(r'[\s"\'`]+', '', text)


@dataclass(frozen=True, order=True)
class AlignKey:
    """对齐键：同一主语 + 同一谓词才允许比较。"""

    subject: str
    predicate: str

    @classmethod
    def of(cls, record: Record) -> AlignKey | None:
        subject = normalize_key_part(record.subject)
        predicate = normalize_key_part(record.predicate)
        if not subject or not predicate:
            return None
        return cls(subject, predicate)

    def as_dict(self) -> dict[str, str]:
        return {'subject': self.subject, 'predicate': self.predicate}


@dataclass
class Record:
    """一条待检查的记录。

    ``supersedes`` 里的 id 可以是本源的裸 id，也可以是 ``source:id``。
    引擎只读该字段，不会修改任何记录。
    """

    id: str
    text: str = ''
    subject: str = ''
    predicate: str = ''
    value: str = ''
    polarity: str = ''
    kind: str = 'fact'
    status: str = 'active'
    source: str = 'main'
    ts: int = 0
    conflict_status: str = ''
    supersedes: tuple[str, ...] = field(default_factory=tuple)
    cross_refs: tuple[dict[str, str], ...] = field(default_factory=tuple)
    tags: tuple[str, ...] = field(default_factory=tuple)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], *, source: str = 'main') -> Record:
        supersedes = _as_string_tuple(data.get('supersedes') or data.get('superseded_by_ids'))
        tags = _as_string_tuple(data.get('tags'))
        return cls(
            id=str(data.get('id') or data.get('memory_id') or ''),
            text=str(data.get('text') or data.get('quote') or data.get('content')
                     or data.get('summary') or ''),
            subject=str(data.get('subject') or ''),
            predicate=str(data.get('predicate') or ''),
            value=str(data.get('value') or data.get('object') or ''),
            polarity=str(data.get('polarity') or '').lower(),
            kind=str(data.get('kind') or 'fact').lower(),
            status=str(data.get('status') or 'active').lower(),
            source=str(data.get('source') or source),
            ts=_as_int(data.get('ts') or data.get('created_at') or data.get('timestamp')),
            conflict_status=str(data.get('conflict_status') or '').lower(),
            supersedes=supersedes,
            cross_refs=_as_cross_refs(data.get('cross_refs')),
            tags=tags,
            raw=dict(data),
        )

    @property
    def key(self) -> AlignKey | None:
        return AlignKey.of(self)

    @property
    def is_active(self) -> bool:
        return self.status == 'active'

    def supersedes_id(self, other: Record) -> bool:
        """判断两条记录是否已由 supersedes 明确接续。"""
        candidates = {
            other.id,
            f'{other.source}:{other.id}',
        }
        return bool(candidates & set(self.supersedes))

    def as_evidence(self) -> dict[str, Any]:
        return {
            'source': self.source,
            'id': self.id,
            'text': self.text,
            'subject': self.subject,
            'predicate': self.predicate,
            'value': self.value,
            'polarity': self.polarity,
            'kind': self.kind,
            'status': self.status,
            'ts': self.ts,
            'conflict_status': self.conflict_status,
            'cross_refs': [dict(ref) for ref in self.cross_refs],
            'tags': list(self.tags),
        }


def _as_string_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return tuple(part.strip() for part in value.split(',') if part.strip())
    if isinstance(value, (list, tuple, set)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


def _as_cross_refs(value: Any) -> tuple[dict[str, str], ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    out: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        source = str(item.get('source') or '').strip()
        ref_id = str(item.get('id') or '').strip()
        if source and ref_id:
            out.append({'source': source, 'id': ref_id})
    return tuple(out)


def _as_int(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def records_from_payload(payload: Any, *, source: str = 'main') -> list[Record]:
    """接受列表、``{"records": [...]}`` 或单条 mapping。"""
    if isinstance(payload, Mapping):
        items = payload.get('records') or payload.get('memories') or []
        if not items and 'id' in payload:
            items = [payload]
    elif isinstance(payload, list):
        items = payload
    else:
        items = []
    records: list[Record] = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            continue
        record = Record.from_mapping(item, source=source)
        if not record.id:
            record.id = f'{source}:{index}'
        records.append(record)
    return records
