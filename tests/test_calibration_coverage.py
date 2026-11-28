"""Coverage is selected from metadata before any expert or judge scores exist."""
from pathlib import Path

from heerbench.config import load_config
from heerbench.dataset import Dataset
from heerbench.judge_validation import select_validation_sample
from heerbench.planning import create_plan
from heerbench.util import read_jsonl


ROOT = Path(__file__).resolve().parents[1]


def test_eleven_scenario_panel_covers_heldout_abf_without_component_leakage():
    questions, chains, records = {}, [], []
    for case_number in range(1, 12):
        case = f'C{case_number}'
        for component in (1, 2):
            ids = {}
            for stage, condition in [('A', 'E1'), ('B', 'E2'), ('F', 'E3')]:
                qid = f'{case}-{component}-{stage}'
                ids[stage] = qid
                questions[qid] = {'question_id': qid, 'case_id': case, 'abf_stage': stage}
                for model in ('fixture-small', 'fixture-large'):
                    records.append({'task_id': qid + '-' + model, 'question_id': qid,
                                    'model_id': model, 'condition': condition, 'repetition': 1,
                                    'generation_status': 'succeeded',
                                    'text': 'UNIT TEST FIXTURE, NOT AN EXPERIMENTAL RESPONSE.'})
            chains.append({'a_ids': [ids['A']], 'b_ids': [ids['B']], 'f_ids': [ids['F']]})
    sample = select_validation_sample(records, questions, chains, n=60, development_n=10)
    held_pairs = {(r['case_id'], r['abf_stage']) for r in sample['heldout']}
    assert held_pairs == {(f'C{i}', stage) for i in range(1, 12) for stage in ('A', 'B', 'F')}
    assert sample['diagnostics']['heldout']['absent_population_case_stage_pairs'] == []
    groups = {split: {a['group_id'] for a in sample['assignment'] if a['split'] == split}
              for split in ('development', 'heldout')}
    assert groups['development'].isdisjoint(groups['heldout'])
    assert len(sample['development']) == 10 and len(sample['heldout']) == 50
    # Answer text and arbitrary supplied scores cannot change membership.
    changed = [dict(r, text='A deliberately poor answer.', criterion_score=0) for r in records]
    second = select_validation_sample(changed, questions, chains, n=60, development_n=10)
    assert [a['task_id'] for a in sample['assignment']] == [a['task_id'] for a in second['assignment']]


def test_default_pilot_supports_full_scenario_stage_validation_panel(tmp_path):
    """Exercise the actual selected graph, with fabricated content only for sampling."""
    config = load_config(ROOT / 'configs/pilot.yaml')
    dataset = Dataset(config['dataset'])
    destination = tmp_path / 'sampling_fixture'
    manifest = create_plan(config, dataset, destination)
    records = [{**row, 'task_id': row['request_id'], 'generation_status': 'succeeded',
                'text': 'SAMPLING FIXTURE ONLY. NO MODEL WAS CALLED.'}
               for row in read_jsonl(destination / 'plan.jsonl')]
    sample = select_validation_sample(records, dataset.by_id, dataset.chains,
                                      n=60, development_n=10, seed=config['seed'])
    assert manifest['n_chains'] == 2 * len(dataset.packets)
    assert len(sample['development']) == 10 and len(sample['heldout']) == 50
    assert sample['diagnostics']['heldout']['absent_population_case_stage_pairs'] == []
    assert {r['case_id'] for r in sample['heldout']} == set(dataset.packets)
    assert {r['abf_stage'] for r in sample['heldout'] if r['case_id'] == 'C11'} == {'A', 'B', 'F'}
    split_groups = {split: {r['group_id'] for r in sample['assignment'] if r['split'] == split}
                    for split in ('development', 'heldout')}
    assert split_groups['development'].isdisjoint(split_groups['heldout'])
