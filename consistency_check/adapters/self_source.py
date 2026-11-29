"""层内自比：把主源自己当作参照源。

这是通用版的必做项，零依赖。它不读取任何外挂存储，只把主源里
同一主语 + 同一谓词、都 active、又没有 supersedes 接续的记录摆在一起。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from ..models import AlignKey, Record


class SelfSource:
    name = 'self'

    def __init__(self, records: Sequence[Record]) -> None:
        self._records = tuple(records)

    def fetch_related(self, aligning_keys: Sequence[AlignKey]) -> list[Record]:
        keys = set(aligning_keys)
        return [replace(record, source=self.name)
                for record in self._records
                if record.is_active and record.key in keys]
