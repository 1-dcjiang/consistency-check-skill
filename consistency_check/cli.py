"""CLI：宿主或 Agent 通过文件传入记录，拿到 JSON / Markdown 候选报告。

设计成一次性进程：不建缓存、不写数据库，对话快照只在本次进程内存里。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .adapters.dialog_source import DialogSnapshotSource
from .adapters.temporal_source import TemporalSource
from .engine import ENGINE_VERSION, ConsistencyEngine
from .models import records_from_payload
from .render import render_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='consistency-check',
        description='源无关的一致性检测：登记层主源 + 0..N 个只读参照源。',
    )
    parser.add_argument('--version', action='version', version=ENGINE_VERSION)
    sub = parser.add_subparsers(dest='command', required=True)
    check = sub.add_parser('check', help='运行一次检测，输出候选')
    check.add_argument('--main', required=True, help='主源 JSON 路径')
    check.add_argument('--dialog', help='可选：对话历史快照 JSON 路径（只读、临时）')
    check.add_argument('--temporal', help='可选：temporal_memory export JSON 路径')
    check.add_argument('--out', help='输出路径；省略则打印到 stdout')
    check.add_argument('--format', choices=('json', 'markdown'), default='json')
    check.add_argument('--no-self', action='store_true', help='关闭层内自比（不推荐）')
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload = _load_json(Path(args.main))
        records = records_from_payload(payload, source='main')
        sources = []
        if args.dialog:
            sources.append(DialogSnapshotSource(_load_json(Path(args.dialog))))
        if args.temporal:
            sources.append(TemporalSource(_load_json(Path(args.temporal))))
        report = ConsistencyEngine(
            records, sources, include_self=not args.no_self,
        ).run()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f'consistency-check: 输入读取失败：{exc}', file=sys.stderr)
        return 2

    output = render_markdown(report) if args.format == 'markdown' else \
        json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(output, encoding='utf-8')
        print(f'已写入 {args.out}；候选 {report["summary"]["candidate_pairs"]} 对',
              file=sys.stderr)
    else:
        print(output)
    return 0


def _load_json(path: Path) -> Any:
    text = path.read_text(encoding='utf-8-sig')
    return json.loads(text)


if __name__ == '__main__':
    raise SystemExit(main())
