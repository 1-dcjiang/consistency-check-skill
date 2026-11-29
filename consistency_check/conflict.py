"""保守矛盾判定。

只做“能解释清楚的冲突”：同一主语 + 同一谓词、都 active、没有 supersedes
接续、值确实不同。其余一律不报——漏报优先于误报。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import Record, normalize_text

_SUPPORTED_KINDS = {
    'fact', 'preference', 'decision', 'identity', 'location',
    'attribute', 'residence', 'workplace', 'name', 'plan',
}
_EVENT_KINDS = {'event', 'hypothesis', 'episode'}
_PREFERENCE_WORDS = ('不喜欢', '讨厌', '反感', 'dislike', "don't like", 'do not like')


@dataclass(frozen=True)
class ConflictCandidate:
    main: Record
    ref: Record
    reason: str
    question: str
    relation: str
    confidence: str

    def as_dict(self) -> dict[str, Any]:
        return {
            'main_id': self.main.id,
            'ref_source': self.ref.source,
            'ref_id': self.ref.id,
            'key': self.main.key.as_dict() if self.main.key else {},
            'kind': _effective_kind(self.main, self.ref),
            'relation': self.relation,
            'confidence': self.confidence,
            'reason': self.reason,
            'question': self.question,
            'evidence': {
                'main': self.main.as_evidence(),
                'ref': self.ref.as_evidence(),
            },
            'decision': 'pending_user',
        }


def detect(main: Record, ref: Record) -> ConflictCandidate | None:
    if not main.is_active or not ref.is_active:
        return None
    if main.conflict_status in {'resolved', 'conflicting'}:
        return None
    if main.id == ref.id and main.source == ref.source:
        return None
    if main.supersedes_id(ref) or ref.supersedes_id(main):
        return None
    key = main.key
    if key is None or key != ref.key:
        return None

    kind = _effective_kind(main, ref)
    if kind in _EVENT_KINDS:
        return None
    if kind not in _SUPPORTED_KINDS:
        return None

    main_value = normalize_text(main.value)
    ref_value = normalize_text(ref.value)
    if not main_value or not ref_value:
        return None

    if kind == 'preference':
        main_pol = _polarity(main)
        ref_pol = _polarity(ref)
        if not main_pol or not ref_pol or main_pol == ref_pol:
            return None
        if not _same_object(main_value, ref_value):
            return None
        return ConflictCandidate(
            main=main, ref=ref,
            reason='同一偏好对象出现相反极性（喜欢 / 不喜欢）',
            question='这是同一条偏好的更正，还是两个不同对象/不同语境？',
            relation='preference_polarity',
            confidence='high',
        )

    if main_value == ref_value:
        return None
    if not _value_shape_compatible(main_value, ref_value):
        return None
    return ConflictCandidate(
        main=main, ref=ref,
        reason=f'同一对齐键「{key.subject} / {key.predicate}」出现不同值',
        question=_question_for(kind),
        relation='same_key_different_value',
        confidence='high',
    )


def _effective_kind(main: Record, ref: Record) -> str:
    if _EVENT_KINDS & {main.kind, ref.kind}:
        return 'event'
    if 'preference' in {main.kind, ref.kind}:
        return 'preference'
    if main.kind in _SUPPORTED_KINDS:
        return main.kind
    if ref.kind in _SUPPORTED_KINDS:
        return ref.kind
    return 'unknown'


def _polarity(record: Record) -> str:
    if record.polarity in {'positive', 'negative'}:
        return record.polarity
    text = normalize_text(f'{record.text} {record.value}')
    if any(word in text for word in _PREFERENCE_WORDS):
        return 'negative'
    if '喜欢' in text or ' like ' in f' {text} ':
        return 'positive'
    return ''


def _same_object(left: str, right: str) -> bool:
    if left == right:
        return True
    # 只接受“短词被长词包含”的保守别名，例如「猫」/「猫咪」。
    short, long = sorted((left, right), key=len)
    return len(short) >= 2 and short in long and len(long) - len(short) <= 2


def _value_shape_compatible(left: str, right: str) -> bool:
    """值类型差异太大时视为不同对象，不报。

    例如一个是日期、一个是地点；或一条是长句、一条只有短词。
    """
    left_shape = _shape(left)
    right_shape = _shape(right)
    return not (left_shape and right_shape and left_shape != right_shape)


def _shape(value: str) -> str:
    if any(ch.isdigit() for ch in value) and len(value) <= 24:
        return 'numeric'
    if any(mark in value for mark in ('年', '月', '日')):
        return 'date'
    if len(value) > 40:
        return 'long'
    return 'short'


def _question_for(kind: str) -> str:
    if kind == 'preference':
        return '这是同一条偏好的更正，还是两个不同对象/不同语境？'
    if kind == 'identity':
        return '这是改名/改称呼，还是两个不同的人？'
    if kind in {'location', 'residence', 'workplace'}:
        return '这是位置发生了更正，还是两个不同地点？'
    if kind in {'decision', 'plan'}:
        return '这是计划改了，还是两个并行的计划？'
    return '这是同一对象的新旧说法，还是两个不同对象？'
