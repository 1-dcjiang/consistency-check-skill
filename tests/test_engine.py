from __future__ import annotations

import json
from pathlib import Path

from consistency_check.adapters.dialog_source import DialogSnapshotSource
from consistency_check.adapters.temporal_source import TemporalSource
from consistency_check.cli import main as cli_main
from consistency_check.engine import ConsistencyEngine
from consistency_check.extract import is_hypothesis_text
from consistency_check.models import Record, records_from_payload
from consistency_check.render import render_markdown


def make_engine(payload, **kwargs):
    return ConsistencyEngine(records_from_payload(payload), **kwargs)


def test_self_conflict_reports_suspected_pair():
    report = make_engine([
        {'id': 'm1', 'text': '钥匙放在蓝抽屉', 'ts': 1},
        {'id': 'm2', 'text': '钥匙放在黑抽屉', 'ts': 2},
    ]).run()
    assert report['summary']['candidate_pairs'] == 1
    candidate = report['candidates'][0]
    assert candidate['main_id'] == 'm1'
    assert candidate['ref_source'] == 'self'
    assert candidate['ref_id'] == 'm2'
    assert candidate['relation'] == 'same_key_different_value'
    assert candidate['decision'] == 'pending_user'
    assert report['records'][0]['conflict_status'] == 'suspected'
    assert report['records'][1]['conflict_status'] == 'suspected'
    assert {'source': 'self', 'id': 'm2'} in report['records'][0]['cross_refs']


def test_no_reference_no_conflict():
    report = make_engine([
        {'id': 'm1', 'text': '钥匙放在蓝抽屉'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 0
    assert report['candidates'] == []
    assert report['records'][0]['conflict_status'] == 'none'


def test_supersedes_suppresses_conflict():
    report = make_engine([
        {'id': 'm1', 'text': '钥匙放在蓝抽屉', 'ts': 1, 'supersedes': []},
        {'id': 'm2', 'text': '钥匙放在黑抽屉', 'ts': 2, 'supersedes': ['m1']},
    ]).run()
    assert report['summary']['candidate_pairs'] == 0


def test_preference_polarity_only():
    report = make_engine([
        {'id': 'm1', 'text': '我喜欢猫'},
        {'id': 'm2', 'text': '我不喜欢猫'},
        {'id': 'm3', 'text': '我喜欢狗'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 1
    assert report['candidates'][0]['relation'] == 'preference_polarity'
    assert report['candidates'][0]['ref_id'] == 'm2'


def test_dialog_message_without_role_is_ignored():
    report = ConsistencyEngine(
        records_from_payload([{'id': 'm1', 'text': '我住在南京'}]),
        [DialogSnapshotSource({'messages': [
            {'content': '我住在北京'},
            {'role': 'assistant', 'content': '我住在杭州'},
            {'role': 'user', 'content': '我住在苏州'},
        ]})],
    ).run()
    assert report['summary']['candidate_pairs'] == 1
    assert report['candidates'][0]['ref_id'] == 'dialog:2'
    assert report['candidates'][0]['evidence']['ref']['text'] == '我住在苏州'


def test_dialog_snapshot_conflict_is_read_only():
    main = records_from_payload([{'id': 'm1', 'text': '我住在苏州'}])
    report = ConsistencyEngine(
        main,
        [DialogSnapshotSource({'messages': [
            {'role': 'user', 'content': '我住在南京'},
            {'role': 'assistant', 'content': '你住在北京'},
        ]})],
    ).run()
    assert report['summary']['candidate_pairs'] == 1
    candidate = report['candidates'][0]
    assert candidate['ref_source'] == 'dialog'
    assert candidate['ref_id'] == 'dialog:0'
    assert report['diagnostics']['dialogue_snapshot'] == 'ephemeral'
    assert report['diagnostics']['writeback'] == 'never'


def test_no_dialog_source_only_runs_self_check():
    report = make_engine([{'id': 'm1', 'text': '我住在苏州'}]).run()
    assert report['sources'] == ['self']
    assert report['summary']['source_errors'] == 0
    assert report['candidates'] == []


def test_temporal_adapter_maps_export_semantics():
    payload = {
        'semantics': [
            {'id': 's1', 'content': '我不喜欢猫', 'kind': 'preference',
             'status': 'active'},
            {'id': 's2', 'content': '我喜欢猫', 'kind': 'preference',
             'status': 'archived'},
        ],
        'anchors': [],
    }
    report = ConsistencyEngine(
        records_from_payload([{'id': 'm1', 'text': '我喜欢猫'}]),
        [TemporalSource(payload)],
    ).run()
    assert report['summary']['candidate_pairs'] == 1
    assert report['candidates'][0]['ref_source'] == 'temporal'
    assert report['candidates'][0]['ref_id'] == 's1'


def test_temporal_malformed_sections_do_not_crash():
    source = TemporalSource({'semantics': 42, 'anchors': 'not-a-list'})
    assert source.fetch_related([]) == []
    report = ConsistencyEngine(
        records_from_payload([{'id': 'm1', 'text': '我喜欢猫'}]),
        [source],
    ).run()
    assert report['summary']['source_errors'] == 0


def test_broken_source_does_not_break_engine():
    class BadSource:
        name = 'bad'

        def fetch_related(self, aligning_keys):
            raise RuntimeError('boom')

    report = ConsistencyEngine(
        records_from_payload([
            {'id': 'm1', 'text': '钥匙放在蓝抽屉', 'ts': 1},
            {'id': 'm2', 'text': '钥匙放在黑抽屉', 'ts': 2},
        ]),
        [BadSource()],
    ).run()
    assert report['summary']['source_errors'] == 1
    assert report['source_errors'][0]['source'] == 'bad'
    assert report['summary']['candidate_pairs'] == 1


def test_cli_writes_only_explicit_report(tmp_path: Path):
    main_path = tmp_path / 'main.json'
    dialog_path = tmp_path / 'dialog.json'
    out_path = tmp_path / 'report.json'
    main_path.write_text(json.dumps([
        {'id': 'm1', 'text': '我住在苏州'},
    ], ensure_ascii=False), encoding='utf-8')
    dialog_path.write_text(json.dumps({'messages': [
        {'role': 'user', 'content': '我住在南京'},
    ]}, ensure_ascii=False), encoding='utf-8')
    code = cli_main([
        'check', '--main', str(main_path), '--dialog', str(dialog_path),
        '--out', str(out_path),
    ])
    assert code == 0
    assert out_path.exists()
    files = {path.name for path in tmp_path.iterdir() if path.is_file()}
    assert files == {'main.json', 'dialog.json', 'report.json'}
    report = json.loads(out_path.read_text(encoding='utf-8'))
    assert report['summary']['candidate_pairs'] == 1


def test_cli_rejects_oversized_input(tmp_path: Path, capsys):
    main_path = tmp_path / 'main.json'
    main_path.write_text(json.dumps([{'id': 'm1', 'text': '我住在苏州'}]),
                         encoding='utf-8')
    code = cli_main(['check', '--main', str(main_path), '--max-input-bytes', '5'])
    assert code == 2
    assert '超过大小上限' in capsys.readouterr().err


def test_cli_refuses_to_overwrite_input(tmp_path: Path, capsys):
    main_path = tmp_path / 'main.json'
    original = json.dumps([{'id': 'm1', 'text': '我住在苏州'}], ensure_ascii=False)
    main_path.write_text(original, encoding='utf-8')
    code = cli_main(['check', '--main', str(main_path), '--out', str(main_path)])
    assert code == 2
    assert main_path.read_text(encoding='utf-8') == original
    assert '不能覆盖输入文件' in capsys.readouterr().err


def test_cli_reports_write_failure(tmp_path: Path, capsys):
    main_path = tmp_path / 'main.json'
    main_path.write_text(json.dumps([{'id': 'm1', 'text': '我住在苏州'}]),
                         encoding='utf-8')
    code = cli_main(['check', '--main', str(main_path),
                     '--out', str(tmp_path / 'missing' / 'report.json')])
    assert code == 2
    assert '报告写入失败' in capsys.readouterr().err


def test_existing_cross_refs_and_resolved_status_are_preserved():
    report = make_engine([
        {'id': 'm1', 'text': '钥匙放在蓝抽屉', 'cross_refs': [
            {'source': 'dialog', 'id': 'turn_9'},
        ]},
        {'id': 'm2', 'text': '钥匙放在黑抽屉',
         'conflict_status': 'resolved', 'supersedes': ['m1']},
    ]).run()
    record = next(item for item in report['records'] if item['id'] == 'm1')
    assert {'source': 'dialog', 'id': 'turn_9'} in record['cross_refs']
    resolved = next(item for item in report['records'] if item['id'] == 'm2')
    assert resolved['conflict_status'] == 'resolved'
    assert report['summary']['candidate_pairs'] == 0


def test_bare_zai_clause_is_not_a_location():
    report = make_engine([
        {'id': 'm1', 'text': '我在家学习 Python'},
        {'id': 'm2', 'text': '我在家写论文'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 0


def test_location_requires_a_placement_verb():
    report = make_engine([
        {'id': 'm1', 'text': '钥匙放在蓝抽屉'},
        {'id': 'm2', 'text': '钥匙放在黑抽屉'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 1


def test_other_verbs_are_not_mistaken_for_location():
    report = make_engine([
        {'id': 'm1', 'text': '我挂电话'},
        {'id': 'm2', 'text': '我收邮件'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 0


def test_preference_different_objects_are_not_conflict():
    report = make_engine([
        {'id': 'm1', 'text': '我喜欢喝咖啡'},
        {'id': 'm2', 'text': '我不喜欢喝茶'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 0


def test_preference_same_object_opposite_polarity_is_conflict():
    report = make_engine([
        {'id': 'm1', 'text': '我喜欢喝咖啡'},
        {'id': 'm2', 'text': '我不喜欢喝咖啡'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 1
    assert report['candidates'][0]['relation'] == 'preference_polarity'


def test_hypothesis_and_roleplay_are_not_evidence():
    report = ConsistencyEngine(
        records_from_payload([{'id': 'm1', 'text': '我喜欢咖啡'}]),
        [DialogSnapshotSource({'messages': [
            {'role': 'user', 'content': '假设我讨厌咖啡'},
            {'role': 'user', 'content': '角色扮演：我讨厌咖啡'},
            {'role': 'user', 'content': '我不喜欢喝茶'},
        ]})],
    ).run()
    assert report['summary']['candidate_pairs'] == 0


def test_hypothesis_text_is_skipped_in_self_source():
    report = make_engine([
        {'id': 'm1', 'text': '假设我讨厌咖啡'},
        {'id': 'm2', 'text': '我喜欢咖啡'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 0


def test_trailing_condition_does_not_erase_a_real_fact():
    assert not is_hypothesis_text('我对花生过敏，如果我在外面吃饭请提醒我')


def test_temporal_hypothesis_is_skipped():
    report = ConsistencyEngine(
        records_from_payload([{'id': 'm1', 'text': '我喜欢咖啡'}]),
        [TemporalSource({'semantics': [
            {'id': 's1', 'content': '假设我讨厌咖啡', 'kind': 'preference',
             'status': 'active'},
        ]})],
    ).run()
    assert report['summary']['candidate_pairs'] == 0


def test_bare_preference_text_is_inferred():
    report = make_engine([
        {'id': 'p1', 'text': '喜欢猫'},
        {'id': 'p2', 'text': '不喜欢猫'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 1
    assert report['candidates'][0]['relation'] == 'preference_polarity'


def test_event_and_unknown_kinds_are_skipped():
    report = make_engine([
        {'id': 'e1', 'subject': '旅行', 'predicate': 'destination',
         'value': '北京', 'kind': 'event'},
        {'id': 'e2', 'subject': '旅行', 'predicate': 'destination',
         'value': '上海', 'kind': 'event'},
        {'id': 'u1', 'subject': '记录', 'predicate': 'field',
         'value': 'A', 'kind': 'custom_kind'},
        {'id': 'u2', 'subject': '记录', 'predicate': 'field',
         'value': 'B', 'kind': 'custom_kind'},
    ]).run()
    assert report['summary']['candidate_pairs'] == 0


def test_duplicate_main_ids_are_rejected():
    records = records_from_payload([
        {'id': 'dup', 'text': '钥匙放在蓝抽屉'},
        {'id': 'dup', 'text': '钥匙放在黑抽屉'},
    ])
    try:
        ConsistencyEngine(records)
    except ValueError as exc:
        assert 'id 重复' in str(exc)
    else:
        raise AssertionError('duplicate ids must be rejected')


def test_malformed_mapping_fields_do_not_crash():
    record = Record.from_mapping({
        'id': 42,
        'text': '钥匙放在蓝抽屉',
        'supersedes': 7,
        'tags': 9,
        'ts': float('inf'),
        'cross_refs': 'not-a-list',
    })
    assert record.id == '42'
    assert record.supersedes == ()
    assert record.tags == ()
    assert record.ts == 0


def test_missing_ids_are_stable_and_aligned():
    report = make_engine([
        {'text': '钥匙放在蓝抽屉', 'ts': 1},
        {'text': '钥匙放在黑抽屉', 'ts': 2},
    ]).run()
    assert [record['id'] for record in report['records']] == ['main:0', 'main:1']
    assert report['summary']['candidate_pairs'] == 1


def test_markdown_escapes_untrusted_record_content():
    report = make_engine([
        {'id': 'm1', 'subject': '钥匙', 'predicate': 'location',
         'value': '蓝抽屉',
         'text': '<script>alert(1)</script>\n## injected [x](javascript:alert(1))',
         'ts': 1},
        {'id': 'm2', 'text': '钥匙放在黑抽屉', 'ts': 2},
    ]).run()
    markdown = render_markdown(report)
    assert '<script>' not in markdown
    assert '&lt;script&gt;' in markdown
    assert not any(line.startswith('## injected') for line in markdown.splitlines())


def test_markdown_keeps_decision_with_user():
    report = make_engine([
        {'id': 'm1', 'text': '钥匙放在蓝抽屉', 'ts': 1},
        {'id': 'm2', 'text': '钥匙放在黑抽屉', 'ts': 2},
    ]).run()
    markdown = render_markdown(report)
    assert '只给候选' in markdown
    assert '裁决选项' in markdown
    assert '钥匙放在蓝抽屉' in markdown
