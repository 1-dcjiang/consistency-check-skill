"""把引擎报告渲染成便于用户裁决的 Markdown。

所有来自记忆记录的内容都按不可信数据处理：压成单行、放进加长 code span，
不拼进标题、链接或裸 HTML。这样即使记录里带 `[x](javascript:...)` 或
`<script>`，报告渲染器也只会把它当文字。
"""

from __future__ import annotations

import html
import re
from typing import Any

_TICKS = re.compile(r'`+')


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        '# 一致性检测报告',
        '',
        '本报告只给候选，不替用户裁决；没有写回任何记忆源。',
        '',
        f'- 主源记录：{report["summary"]["main_records"]}',
        f'- 活跃记录：{report["summary"]["active_records"]}',
        f'- 疑似冲突对：{report["summary"]["candidate_pairs"]}',
        f'- 参照源：{", ".join(_code(source) for source in (report.get("sources") or [])) or "无"}',
        '',
    ]
    candidates = report.get('candidates') or []
    if not candidates:
        lines += [
            '## 结果',
            '',
            '未发现可解释的层内或跨源矛盾。',
            '',
            ('> 这是保守判定：没有命中不等于事实一定正确，只表示当前记录里没有'
             '同一对齐键下的明确不同值。'),
            '',
        ]
    for index, item in enumerate(candidates, 1):
        main = item['evidence']['main']
        ref = item['evidence']['ref']
        key = item.get('key') or {}
        ref_source = item.get('ref_source', '')
        ref_id = ref.get('id', '')
        lines += [
            f'## {index}. 疑似冲突',
            '',
            f'- 原因：{_code(item.get("reason", ""))}',
            (f'- 对齐键：{_code(key.get("subject", ""))} / '
             f'{_code(key.get("predicate", ""))}'),
            f'- 关系：{_code(item.get("relation", ""))}',
            f'- 参照源：{_code(item.get("ref_source", ""))}',
            '',
            '**主源记录**',
            '',
            f'- id：{_code(main.get("id", ""))}',
            f'- 原文：{_code(main.get("text", ""))}',
            f'- 值：{_code(main.get("value", ""))}',
            '',
            '**参照记录**',
            '',
            f'- id：{_code(f"{ref_source}:{ref_id}")}',
            f'- 原文：{_code(ref.get("text", ""))}',
            f'- 值：{_code(ref.get("value", ""))}',
            '',
            f'**要向用户确认**：{_text(item.get("question", ""))}',
            '',
            ('裁决选项：这是更正（保留新值）/ 两者都保留（不同对象或不同语境）/ '
             '先不处理。引擎不会自动选。'),
            '',
        ]
    errors = report.get('source_errors') or []
    if errors:
        lines += ['## 参照源错误', '']
        for error in errors:
            lines.append(
                f'- {_code(error.get("source", ""))}：'
                f'{_code(error.get("error", ""))} '
                f'{_code(error.get("message", ""))}'
            )
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def _code(value: Any) -> str:
    """把任意文本变成安全的行内 code span。"""
    text = str(value or '').replace('\r', '').replace('\n', '\\n')
    text = html.escape(text, quote=False)
    longest = max((len(match.group(0)) for match in _TICKS.finditer(text)), default=0)
    fence = '`' * (longest + 1)
    pad = ' ' if text.startswith(('`', ' ')) or text.endswith(('`', ' ')) else ''
    return f'{fence}{pad}{text}{pad}{fence}'


def _text(value: Any) -> str:
    """安全的一行普通文本，不引入 HTML 与 Markdown 结构。"""
    text = str(value or '').replace('\r', ' ').replace('\n', ' ')
    text = html.escape(text, quote=False)
    for char in ('\\', '`', '*', '_', '[', ']'):
        text = text.replace(char, '\\' + char)
    return text
