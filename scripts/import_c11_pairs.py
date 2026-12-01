"""Import a colleague's fixed DeepSeek/high C11 answers for paired UMT grading.

Reads two JSONL files or ZIPs with E1/E2/E3/HB-C11-*.txt answer files.
Writes the additional-judge item format. Does not call a provider or alter runs.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from heerbench.dataset import Dataset
from heerbench.extra_judges import criterion_rows
from heerbench.judge import SYSTEM_PROMPT, build_judge_request
from heerbench.util import project_root


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def read_answers(path):
    """Retain supplied observations only; never invent a full 74-answer run."""
    records = []
    if path.suffix.lower() == '.zip':
        with ZipFile(path) as archive:
            for entry in archive.infolist():
                name = PurePosixPath(entry.filename.replace('\\', '/'))
                if entry.is_dir() or not re.fullmatch(r'HB-C11-[ABF]\d+\.txt', name.name):
                    continue
                if name.parent.name not in {'E1', 'E2', 'E3'}:
                    raise ValueError(f'Answer needs its actual E1/E2/E3 directory: {entry.filename}')
                text = archive.read(entry).decode('utf-8-sig')
                records.append({'question_id': name.stem, 'condition': name.parent.name,
                                'repetition': 1, 'answer_text': text,
                                'state': 'succeeded' if text.strip() else 'missing_export',
                                'source_entry': entry.filename})
    else:
        for line_number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f'{path.name}:{line_number}: expected a JSON object')
            row.setdefault('answer_text', row.get('text', ''))
            row.setdefault('repetition', 1)
            # An explicitly recorded returned empty answer may be judged as an omission.
            # A blank exported file without that evidence is missing data.
            row.setdefault('state', 'succeeded' if row['answer_text'].strip() else 'missing_export')
            row.setdefault('source_entry', f'line {line_number}')
            records.append(row)
    if not records:
        raise ValueError(f'No C11 answer observations found in {path}')
    return records


def criteria_for(contract):
    return criterion_rows(asdict(contract))


def import_pairs(args):
    meta = json.loads(args.metadata.read_text(encoding='utf-8-sig'))
    if meta.get('model_id') != 'deepseek_v4_flash' or meta.get('reasoning_effort') != 'high':
        raise ValueError('Metadata must identify the reported deepseek_v4_flash/high experiment.')
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError('Output already exists. Use a new import folder; originals are never overwritten.')
    # Use the exact original grading instructions, not a new rubric or UMT-specific prompt.
    source = args.source_segment.resolve()
    cfg = json.loads((source / 'config.frozen.json').read_text(encoding='utf-8-sig'))
    ds = Dataset(cfg['dataset'])
    system = cfg.get('judge_system', SYSTEM_PROMPT)
    primary = next(m for m in cfg['judge_models'] if m['id'] == cfg['judge']['primary'])
    items, seen, summaries = [], {}, {}
    for variant, path in [('no_umt', args.no_umt), ('umt', args.umt)]:
        rows = read_answers(path)
        by_key = {}
        for row in rows:
            qid, condition, repetition = row.get('question_id'), row.get('condition'), row['repetition']
            if qid not in ds.by_id or ds.by_id[qid]['case_id'] != 'C11':
                raise ValueError(f'Unknown C11 question: {qid}')
            if condition not in {'E1', 'E2', 'E3'}:
                raise ValueError(f'{qid}: supply the actual experimental condition, E1/E2/E3')
            if ds.by_id[qid]['abf_stage'] == 'A' and condition != 'E1':
                raise ValueError(f'{qid}: A answers are shared; E2/E3 labels need clarification before import')
            if type(repetition) is not int or repetition < 1 or not isinstance(row['answer_text'], str):
                raise ValueError('Repetition must be a positive integer and answer_text must be text')
            key = (qid, condition, repetition)
            if key in by_key:
                raise ValueError(f'Duplicate observation in {variant}: {key}')
            by_key[key] = row
        seen[variant] = set(by_key)
        for (qid, condition, repetition), row in sorted(by_key.items()):
            question = ds.by_id[qid]
            state = row['state']
            if state not in {'succeeded', 'failed', 'blocked', 'missing_export', 'uncertain'}:
                raise ValueError(f'Unsupported source state {state!r}; retain the actual outcome explicitly')
            text = row['answer_text']
            if '<scenario_documents>' in text and 'preceding_analytical_outputs' in text and 'current_question' in text:
                state = 'missing_export'
            contract = build_judge_request(question, text, ds.judge_sources(qid),
                                          ds.for_question(ds.errors, qid),
                                          ds.for_question(ds.local_errors, qid), system_prompt=system)
            supplied_parents = row.get('actual_parent_answers')
            alignment = meta.get('condition_inputs_verified', {}).get(condition)
            parent_context = []
            for pid in ds.parents.get(qid, ()) if condition != 'E1' else ():
                if supplied_parents is not None and pid in supplied_parents:
                    ptext, basis = supplied_parents[pid], 'actual_parent_reported_in_export'
                elif condition == 'E2':
                    ptext, basis = ds.by_id[pid]['expected_answer'], 'expected_E2_parent_not_verified_actual'
                else:
                    pc = 'E1' if ds.by_id[pid]['abf_stage'] == 'A' else 'E3'
                    parent = by_key.get((pid, pc, repetition))
                    ptext = parent['answer_text'] if parent else None
                    basis = 'same_arm_parent_output_not_verified_actual'
                parent_context.append({'question_id': pid, 'text': ptext, 'basis': basis})
            generation_id = f'{qid}/{condition}/r{repetition}'
            items.append({'item_id': f'c11_deepseek_high_{variant}::{generation_id}',
                          'source_segment': str(out), 'generation_id': generation_id,
                          'study': 'c11_deepseek_high', 'model_id': f'deepseek_v4_flash_high_{variant}',
                          'model_family': 'DeepSeek', 'variant': variant, 'case_id': 'C11',
                          'question_id': qid, 'task_id': qid, 'stage': question['abf_stage'],
                          'condition': condition, 'repetition': repetition, 'answer_text': text,
                          'generation_state': state, 'subsets': ['colleague', 'c11'],
                          'chain_ids': [c['chain_id'] for c in ds.chains if qid in ds.chain_nodes(c['chain_id'])],
                          'contract': asdict(contract), 'criteria': criteria_for(contract),
                          'baseline': {'judge_id': primary['id'], 'state': 'not_started', 'judgement': None},
                          'parent_answers': parent_context, 'context': {'parents': parent_context},
                          'protocol_alignment_verified': alignment,
                          'external_metadata': meta, 'source_entry': row['source_entry'],
                          'output_limit_reached': row.get('output_limit_reached'),
                          'actual_prompt_available_in_source': isinstance(row.get('actual_prompt'), (str, list, dict)),
                          'note': 'External high reasoning is operator-reported; unknown settings are not inferred. Raw prompts stay in the original input, outside the grader contract.'})
        summaries[variant] = {'observations': len(rows), 'generation_states': dict(Counter(x['generation_state'] for x in items if x['variant'] == variant)),
                              'by_stage_condition': dict(Counter(x['stage'] + '/' + x['condition'] for x in items if x['variant'] == variant))}
    matched = seen['no_umt'] & seen['umt']
    summary = {'study': 'c11_deepseek_high', 'arms': summaries,
               'matched_keys': len(matched),
               'unmatched_no_umt': sorted(seen['no_umt'] - seen['umt']),
               'unmatched_umt': sorted(seen['umt'] - seen['no_umt']),
               'expected_if_full_C11_one_repetition': 74,
               'source_judge_segment': str(source), 'source_primary_judge': primary,
               'new_target_api_calls': 0,
               'interpretation': 'Paired within-case comparison. Clean UMT ablation requires verified identical settings and condition inputs apart from UMT. E3 includes changes in earlier generated parents.'}
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'items.jsonl').open('w', encoding='utf-8') as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + '\n')
    write_json(out / 'inventory.json', summary)
    write_json(out / 'metadata.json', meta)
    write_json(out / 'luna_config.json', {'judges': {primary['id']: primary}})
    raw = out / 'original_inputs'
    raw.mkdir()
    for variant, path in [('no_umt', args.no_umt), ('umt', args.umt)]:
        shutil.copyfile(path, raw / (variant + path.suffix.lower()))
    print(json.dumps({k: v for k, v in summary.items() if k != 'source_primary_judge'}, ensure_ascii=False, indent=2))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-umt', type=Path, required=True)
    parser.add_argument('--umt', type=Path, required=True)
    parser.add_argument('--metadata', type=Path, required=True)
    parser.add_argument('--source-segment', type=Path, required=True, help='Original main-study segment providing the frozen v103 rubric configuration')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        import_pairs(args)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f'C11 import: {exc}\n')


if __name__ == '__main__':
    main()
