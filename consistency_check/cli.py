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

DEFAULT_MAX_INPUT_BYTES = 64 * 1024 * 1024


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
    check.add_argument(
        '--max-input-bytes', type=int, default=DEFAULT_MAX_INPUT_BYTES,
        help=f'单个输入 JSON 大小上限，默认 {DEFAULT_MAX_INPUT_BYTES} 字节；0 表示不限',
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.max_input_bytes < 0:
            raise ValueError('--max-input-bytes 不能为负数')
        payload = _load_json(Path(args.main), args.max_input_bytes)
        records = records_from_payload(payload, source='main')
        sources = []
        if args.dialog:
            sources.append(DialogSnapshotSource(
                _load_json(Path(args.dialog), args.max_input_bytes)))
        if args.temporal:
            sources.append(TemporalSource(
                _load_json(Path(args.temporal), args.max_input_bytes)))
        report = ConsistencyEngine(
            records, sources, include_self=not args.no_self,
        ).run()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f'consistency-check: 输入读取失败：{exc}', file=sys.stderr)
        return 2

    output = render_markdown(report) if args.format == 'markdown' else \
        json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out)
        inputs = [Path(args.main)]
        if args.dialog:
            inputs.append(Path(args.dialog))
        if args.temporal:
            inputs.append(Path(args.temporal))
        if _same_path(out_path, inputs):
            print('consistency-check: --out 不能覆盖输入文件', file=sys.stderr)
            return 2
        try:
            out_path.write_text(output, encoding='utf-8')
        except OSError as exc:
            print(f'consistency-check: 报告写入失败：{exc}', file=sys.stderr)
            return 2
        print(f'已写入 {args.out}；候选 {report["summary"]["candidate_pairs"]} 对',
              file=sys.stderr)
    else:
        print(output)
    return 0


def _same_path(out_path: Path, inputs: list[Path]) -> bool:
    out_resolved = out_path.resolve()
    return any(path.resolve() == out_resolved for path in inputs)


def _load_json(path: Path, max_bytes: int) -> Any:
    if max_bytes:
        size = path.stat().st_size
        if size > max_bytes:
            raise ValueError(f'{path} 超过大小上限 {max_bytes} 字节')
    text = path.read_text(encoding='utf-8-sig')
    return json.loads(text)


if __name__ == '__main__':
    raise SystemExit(main())
