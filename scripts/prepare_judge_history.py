"""Reuse the existing 60-answer expert panel without making a new calibration sample."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from heerbench.extra_judges import _dataset, criterion_rows, family
from heerbench.judge import SYSTEM_PROMPT, build_judge_request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selection', type=Path, required=True, help='Original selection.private.json with development/heldout answers and assignment')
    parser.add_argument('--labels', type=Path, required=True, help='Final accepted original reviewer_1.csv (472 labels)')
    parser.add_argument('--source-segment', type=Path, required=True, help='Completed main-study segment with the exact v103 judge instructions')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        selection = json.loads(args.selection.read_text(encoding='utf-8-sig'))
        cfg = json.loads((args.source_segment / 'config.frozen.json').read_text(encoding='utf-8-sig'))
        ds = _dataset(cfg)
        assignments = {a['task_id']: a for a in selection['assignment']}
        records = {r['task_id']: r for split in ('development', 'heldout') for r in selection[split]}
        if set(assignments) != set(records):
            raise ValueError('Original selection assignments and saved answers do not match')
        if args.out.exists() and any(args.out.iterdir()):
            raise ValueError('Choose a new output folder; original labels are not overwritten')
        items, by_blind = [], {}
        for rid, r in records.items():
            a = assignments[rid]
            qid, text = r['question_id'], r.get('text', r.get('answer_text'))
            if not isinstance(text, str):
                raise ValueError(f'Selection does not contain the saved answer for {rid}')
            contract = build_judge_request(ds.by_id[qid], text, ds.judge_sources(qid),
                ds.for_question(ds.errors, qid), ds.for_question(ds.local_errors, qid),
                system_prompt=cfg.get('judge_system', SYSTEM_PROMPT))
            item = {'item_id': 'historical60::' + rid, 'source_segment': str(args.source_segment.resolve()),
                    'generation_id': rid, 'model_id': r['model_id'], 'model_family': family(r['model_id']),
                    'case_id': r['case_id'], 'question_id': qid, 'task_id': qid,
                    'stage': r['abf_stage'], 'condition': r['condition'], 'repetition': r['repetition'],
                    'answer_text': text, 'generation_state': 'succeeded',
                    'subsets': ['calibration', a['split']], 'calibration_split': a['split'],
                    'blind_answer_id': a['blind_answer_id'],
                    'chain_ids': [c['chain_id'] for c in ds.chains if qid in ds.chain_nodes(c['chain_id'])],
                    'contract': asdict(contract), 'criteria': criterion_rows(asdict(contract)),
                    'baseline': {'judge_id': cfg['judge']['primary'], 'state': 'not_imported', 'judgement': None},
                    'note': 'Exact answer reused from historical expert selection; historical heldout is not fresh validation.'}
            items.append(item)
            by_blind[a['blind_answer_id']] = item
        expected = {(i['blind_answer_id'], c['criterion_id']) for i in items for c in i['criteria']}
        labels, seen = [], set()
        with args.labels.open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                key = (row.get('blind_answer_id'), row.get('item_id', row.get('criterion_id')))
                if key not in expected or key in seen:
                    raise ValueError(f'Unknown or duplicate original expert label: {key}')
                item = by_blind[key[0]]
                criterion = next(c for c in item['criteria'] if c['criterion_id'] == key[1])
                allowed = {'satisfied', 'not_satisfied', 'unscorable'} if criterion['kind'] == 'positive' else {'error_present', 'error_absent', 'unscorable'}
                verdict = row['verdict'].strip()
                if verdict not in allowed:
                    raise ValueError(f'Missing/invalid original label for {key}: {verdict!r}')
                seen.add(key)
                labels.append({'item_id': item['item_id'], 'judge_id': 'historical_expert',
                               'criterion_id': key[1], 'kind': criterion['kind'], 'required': criterion['required'],
                               'verdict': verdict, 'status': 'unscorable' if verdict == 'unscorable' else 'succeeded',
                               'rationale': row.get('comment', ''), 'evidence_ids': []})
        if seen != expected:
            raise ValueError(f'The original expert file is missing {len(expected-seen)} labels')
        args.out.mkdir(parents=True, exist_ok=True)
        for name, rows in [('items.jsonl', items), ('expert_ratings.jsonl', labels)]:
            with (args.out / name).open('w', encoding='utf-8') as f:
                for row in rows:
                    f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')
        summary = {'answers': len(items), 'labels': len(labels),
                   'development_answers': sum(i['calibration_split']=='development' for i in items),
                   'historical_heldout_answers': sum(i['calibration_split']=='heldout' for i in items),
                   'source_selection': str(args.selection.resolve()), 'source_labels': str(args.labels.resolve()),
                   'note': 'Use development for any adjustment. The old heldout is a historical comparison; fresh two-person labels provide new evidence.'}
        (args.out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(summary, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f'Historical panel: {exc}\n')


if __name__ == '__main__':
    main()
