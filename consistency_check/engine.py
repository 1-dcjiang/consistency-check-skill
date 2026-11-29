"""源无关的一致性检测引擎。

主源 = 宿主登记层记录；参照源 = 0..N 个只读适配器。
流程固定为：对齐 -> 判矛盾 -> 摆证据请用户裁决。引擎不写回任何源。
"""

from __future__ import annotations

import time
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from .adapters.base import ReferenceSource
from .adapters.self_source import SelfSource
from .conflict import ConflictCandidate, detect
from .extract import enrich_record
from .models import Record

ENGINE_NAME = 'consistency-check'
ENGINE_VERSION = '0.1.2'


class ConsistencyEngine:
    def __init__(self, records: Iterable[Record], sources: Iterable[ReferenceSource] = (),
                 *, include_self: bool = True) -> None:
        normalized: list[Record] = []
        seen_ids: set[str] = set()
        for index, record in enumerate(records):
            rid = str(record.id or f'main:{index}')
            if rid in seen_ids:
                # 重复 id 会让自比把两条不同记录当成同一条，必须拒绝而不是静默漏报。
                raise ValueError(f'主源记录 id 重复：{rid}')
            seen_ids.add(rid)
            normalized.append(enrich_record(replace(record, source='main', id=rid)))
        self.records = normalized
        self.sources = list(sources)
        if include_self and not any(source.name == 'self' for source in self.sources):
            self.sources.insert(0, SelfSource(self.records))

    def run(self) -> dict[str, Any]:
        keys = [record.key for record in self.records
                if record.is_active and record.key is not None]
        keys = list(dict.fromkeys(keys))
        references: list[Record] = []
        source_errors: list[dict[str, str]] = []
        for source in self.sources:
            try:
                fetched = source.fetch_related(keys)
            except Exception as exc:  # noqa: BLE001 - 一个源坏了不拖垮其它源
                source_errors.append({
                    'source': source.name,
                    'error': type(exc).__name__,
                    'message': str(exc)[:160],
                })
                continue
            for ref in fetched:
                references.append(enrich_record(replace(ref, source=source.name)))

        candidates: list[ConflictCandidate] = []
        for main in self.records:
            if not main.is_active or main.key is None:
                continue
            for ref in references:
                if ref.source == 'self' and ref.id == main.id:
                    continue
                candidate = detect(main, ref)
                if candidate is not None:
                    candidates.append(candidate)

        candidates = _dedupe(candidates)
        return self._report(candidates, source_errors)

    def _report(self, candidates: list[ConflictCandidate],
                source_errors: list[dict[str, str]]) -> dict[str, Any]:
        cross_refs: dict[str, list[dict[str, str]]] = {
            record.id: [dict(ref) for ref in record.cross_refs] for record in self.records
        }
        statuses: dict[str, str] = {
            record.id: record.conflict_status or 'none' for record in self.records
        }
        for candidate in candidates:
            main_ref = {'source': candidate.ref.source, 'id': candidate.ref.id}
            if candidate.main.id in cross_refs and main_ref not in cross_refs[candidate.main.id]:
                cross_refs[candidate.main.id].append(main_ref)
            if candidate.main.id in statuses and statuses[candidate.main.id] in {'', 'none'}:
                statuses[candidate.main.id] = 'suspected'
            # 层内自比：主源里两条都该被打上互相引用，而不只是较早的一条。
            if candidate.ref.source == 'self' and candidate.ref.id in cross_refs:
                self_ref = {'source': 'self', 'id': candidate.main.id}
                if self_ref not in cross_refs[candidate.ref.id]:
                    cross_refs[candidate.ref.id].append(self_ref)
                if statuses[candidate.ref.id] in {'', 'none'}:
                    statuses[candidate.ref.id] = 'suspected'

        by_source: dict[str, int] = {}
        for candidate in candidates:
            by_source[candidate.ref.source] = by_source.get(candidate.ref.source, 0) + 1

        return {
            'engine': ENGINE_NAME,
            'version': ENGINE_VERSION,
            'generated_at': int(time.time()),
            'read_only': True,
            'records': [
                {
                    'id': record.id,
                    'text': record.text,
                    'subject': record.subject,
                    'predicate': record.predicate,
                    'value': record.value,
                    'kind': record.kind,
                    'status': record.status,
                    'conflict_status': statuses.get(record.id, 'none'),
                    'cross_refs': cross_refs.get(record.id, []),
                }
                for record in self.records
            ],
            'sources': [source.name for source in self.sources],
            'candidates': [candidate.as_dict() for candidate in candidates],
            'summary': {
                'main_records': len(self.records),
                'active_records': sum(1 for record in self.records if record.is_active),
                'candidate_pairs': len(candidates),
                'records_with_candidates': len({
                    candidate.main.id for candidate in candidates
                }),
                'by_source': by_source,
                'source_errors': len(source_errors),
            },
            'source_errors': source_errors,
            'diagnostics': {
                'decision_owner': 'user',
                'writeback': 'never',
                'dialogue_snapshot': 'ephemeral' if any(
                    source.name == 'dialog' for source in self.sources) else 'absent',
                'policy': 'prefer_missing_over_false_positive',
            },
        }


def _dedupe(candidates: list[ConflictCandidate]) -> list[ConflictCandidate]:
    seen: dict[tuple[str, str, str], ConflictCandidate] = {}
    for candidate in candidates:
        if candidate.ref.source == 'self':
            pair = ('self', *sorted((candidate.main.id, candidate.ref.id)))
        else:
            pair = (candidate.ref.source, candidate.main.id, candidate.ref.id)
        current = seen.get(pair)
        if current is None:
            seen[pair] = candidate
            continue
        # 自比重复对保留较早主记录；跨源重复保留证据更短、噪声更少的一条。
        if (candidate.main.ts, candidate.main.id) < (current.main.ts, current.main.id):
            seen[pair] = candidate
    return list(seen.values())
