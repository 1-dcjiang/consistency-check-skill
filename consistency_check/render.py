"""把引擎报告渲染成便于用户裁决的 Markdown。"""

from __future__ import annotations

from typing import Any


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        '# 一致性检测报告',
        '',
        '本报告只给候选，不替用户裁决；没有写回任何记忆源。',
        '',
        f'- 主源记录：{report["summary"]["main_records"]}',
        f'- 活跃记录：{report["summary"]["active_records"]}',
        f'- 疑似冲突对：{report["summary"]["candidate_pairs"]}',
        f'- 参照源：{", ".join(report.get("sources") or []) or "无"}',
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
        lines += [
            f'## {index}. {item.get("reason", "疑似冲突")}',
            '',
            f'- 对齐键：`{key.get("subject", "")} / {key.get("predicate", "")}`',
            f'- 关系：`{item.get("relation", "")}`',
            f'- 参照源：`{item.get("ref_source", "")}`',
            '',
            '**主源记录**',
            '',
            f'- id：`{main.get("id", "")}`',
            f'- 原文：{main.get("text", "")}',
            f'- 值：`{main.get("value", "")}`',
            '',
            '**参照记录**',
            '',
            f'- id：`{item.get("ref_source", "")}:{ref.get("id", "")}`',
            f'- 原文：{ref.get("text", "")}',
            f'- 值：`{ref.get("value", "")}`',
            '',
            f'**要向用户确认**：{item.get("question", "")}',
            '',
            ('裁决选项：这是更正（保留新值）/ 两者都保留（不同对象或不同语境）/ '
             '先不处理。引擎不会自动选。'),
            '',
        ]
    errors = report.get('source_errors') or []
    if errors:
        lines += ['## 参照源错误', '']
        for error in errors:
            lines.append(f'- `{error.get("source")}`：{error.get("error")} '
                         f'{error.get("message", "")}'.rstrip())
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'
