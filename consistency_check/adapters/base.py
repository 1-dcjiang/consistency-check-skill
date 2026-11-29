"""参照源协议：每个源只实现只读的 fetch_related。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from ..models import AlignKey, Record


class ReferenceSource(Protocol):
    """参照源接口。

    约束：
    - 只读：不得写回主源或自己的存储；
    - 只返回与 aligning_keys 相关的候选，不做最终裁决；
    - 返回的 Record.source 必须是本源的短标识（self/dialog/temporal/...）。
    """

    name: str

    def fetch_related(self, aligning_keys: Sequence[AlignKey]) -> list[Record]:
        ...
