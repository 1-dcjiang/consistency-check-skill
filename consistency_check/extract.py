"""轻量事实抽取：只为没有结构化字段的记录补对齐键。

这不是语义理解模型，只覆盖高置信度、可解释的句式；抽不出来就不参与比较，
符合“漏报优先于误报”的红线。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .models import Record, normalize_text


@dataclass(frozen=True)
class Inferred:
    subject: str
    predicate: str
    value: str
    kind: str
    polarity: str = ''


_NEG = r'(不|没|没有|别|勿)'
# 只认句首或标点后出现的假设/扮演提示。``如果/若/要是`` 只在句首算，
# 避免把「花生过敏，如果在外吃饭」这类带条件的真实事实整句丢掉。
_HYPOTHESIS_START = re.compile(
    r'^(?:假设|假如|假使|要是|如果|若|就当|假装|设想|想象|'
    r'开个玩笑|讲个笑话|角色扮演|扮演|剧本|故事里|设定在|设定为|模拟|梦到|幻想)'
)
_HYPOTHESIS_AFTER_PUNCT = re.compile(
    r'[，,。；;]\s*(?:假设|假如|假使|就当|假装|设想|想象|'
    r'开个玩笑|讲个笑话|角色扮演|扮演|剧本|故事里|设定在|设定为|模拟|梦到|幻想)'
)
_HYPOTHESIS_ANY = re.compile(
    r'角色扮演|role[\s-]?play|in character|hypothetical|what if|pretend|fiction'
)
_HYPOTHESIS_EN_START = re.compile(
    r'^(?:suppose|supposing|what if|if i were|imagine|pretend|role[\s-]?play|in character)'
)


def is_hypothesis_text(text: str) -> bool:
    """保守识别假设/角色扮演/玩笑句；命中就不参与事实比对。"""
    clean = normalize_text(text)
    if not clean:
        return False
    return bool(_HYPOTHESIS_START.search(clean)
                or _HYPOTHESIS_AFTER_PUNCT.search(clean)
                or _HYPOTHESIS_ANY.search(clean)
                or _HYPOTHESIS_EN_START.search(clean))


_ZH_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'^我叫(?P<v>[^，,。！？!?]{1,40})'), 'identity'),
    (re.compile(r'^我的名字(?:是|叫)(?P<v>[^，,。！？!?]{1,40})'), 'identity'),
    (re.compile(r'^我住在(?P<v>[^，,。！？!?]{1,60})'), 'residence'),
    (re.compile(r'^住在(?P<v>[^，,。！？!?]{1,60})'), 'residence'),
    (re.compile(r'^我在(?P<v>[^，,。！？!?]{1,40})(?:工作|上班|读书|上学)'), 'workplace'),
    (re.compile(r'^我(?:决定|打算|准备|计划)(?:要)?去(?P<v>[^，,。！？!?]{1,60})'), 'decision'),
    (re.compile(r'^我' + _NEG + r'?喜欢(?P<v>[^，,。！？!?]{1,60})'), 'preference'),
    (re.compile(r'^' + _NEG + r'?喜欢(?P<v>[^，,。！？!?]{1,60})'), 'preference'),
    (re.compile(r'^我的(?P<p>[^，,。！？!?]{1,30}?)(?:是|在)(?P<v>[^，,。！？!?]{1,60})'), 'attribute'),
    (re.compile(r'^(?P<s>[^，,。！？!?]{1,30}?)(?:放在|搁在|藏在|摆在|挂在|塞[进到去]|收在|存放在|锁在)(?P<v>[^，,。！？!?]{1,60})(?:里|中|上|下|内|边)?$'), 'location'),
)
_EN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'^my name is (?P<v>.+)$', re.IGNORECASE), 'identity'),
    (re.compile(r'^i live in (?P<v>.+)$', re.IGNORECASE), 'residence'),
    (re.compile(r"^i (?:don'?t|do not) like (?P<v>.+)$", re.IGNORECASE), 'preference'),
    (re.compile(r'^i like (?P<v>.+)$', re.IGNORECASE), 'preference'),
    (re.compile(r'^i (?:decided|plan|planning|intend) to go to (?P<v>.+)$', re.IGNORECASE), 'decision'),
    (re.compile(r'^(?P<s>.+?) is (?:in|inside|on) (?P<v>.+)$', re.IGNORECASE), 'location'),
)


def infer_fields(text: str, *, kind_hint: str = '') -> Inferred | None:
    """从一句话抽 subject/predicate/value；抽不出返回 None。"""
    clean = normalize_text(text)
    if not clean:
        return None
    hint = (kind_hint or '').lower()
    for pattern, kind in _ZH_PATTERNS:
        match = pattern.search(clean)
        if not match:
            continue
        groups = match.groupdict()
        value = (groups.get('v') or '').strip()
        if not value:
            continue
        subject = (groups.get('s') or '我').strip()
        if hint in {'preference', 'decision', 'identity', 'residence', 'location', 'attribute'}:
            kind = hint
        if kind == 'identity':
            subject, predicate = '我', 'name'
        elif kind == 'residence':
            subject, predicate = '我', 'residence'
        elif kind == 'workplace':
            subject, predicate = '我', 'workplace'
        elif kind == 'decision':
            subject, predicate = '我', 'decision'
        elif kind == 'preference':
            subject, predicate = '我', 'preference'
            prefix = clean[:clean.find('喜欢')]
            negative = bool(re.search(_NEG, prefix))
            return Inferred(subject, predicate, value, kind,
                            'negative' if negative else 'positive')
        elif kind == 'attribute':
            predicate = groups.get('p') or 'attribute'
        elif kind == 'location':
            predicate = 'location'
        return Inferred(subject, predicate, value, kind)
    for pattern, kind in _EN_PATTERNS:
        match = pattern.search(clean)
        if not match:
            continue
        groups = match.groupdict()
        value = (groups.get('v') or '').strip()
        if not value:
            continue
        subject = (groups.get('s') or 'i').strip()
        if kind == 'identity':
            subject, predicate = 'i', 'name'
        elif kind == 'residence':
            subject, predicate = 'i', 'residence'
        elif kind == 'preference':
            subject, predicate = 'i', 'preference'
            negative = clean.startswith(('i don', 'i do not'))
            return Inferred(subject, predicate, value, kind, 'negative' if negative else 'positive')
        elif kind == 'decision':
            subject, predicate = 'i', 'decision'
        elif kind == 'location':
            predicate = 'location'
        return Inferred(subject, predicate, value, kind)
    return None


def enrich_record(record: Record) -> Record:
    """补齐缺失字段，保留调用方已经给出的结构化值。"""
    if is_hypothesis_text(record.text):
        # 开玩笑、假设、角色扮演里的句子不能进事实对齐；保留原记录但不参与比较。
        record.kind = 'hypothesis'
        return record
    inferred = infer_fields(record.text, kind_hint=record.kind)
    if inferred is None:
        return record
    record.subject = record.subject or inferred.subject
    record.predicate = record.predicate or inferred.predicate
    record.value = record.value or inferred.value
    record.polarity = record.polarity or inferred.polarity
    if record.kind in {'', 'fact'} and inferred.kind:
        record.kind = inferred.kind
    return record


def record_from_text(item: Any, *, source: str, prefix: str, index: int) -> Record | None:
    """把一条自由文本变成可对齐记录；无结构则返回 None。"""
    if not isinstance(item, dict):
        return None
    text = str(item.get('text') or item.get('content') or item.get('summary')
               or item.get('quote') or '').strip()
    if not text:
        return None
    record = Record.from_mapping({**item, 'text': text}, source=source)
    if not record.id:
        record.id = f'{prefix}:{index}'
    record = enrich_record(record)
    if record.key is None:
        return None
    return record
