"""Add the 74 supplied skill-assisted answers to the existing C11 evaluation.

Uses the original frozen grading contract. Does not modify earlier arms or call
any provider. Run from the HEERBench repository root.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from pathlib import Path
from import_c11_pairs import read_answers, criteria_for, write_json
from heerbench.dataset import Dataset
from heerbench.judge import build_judge_request


def key(item):
    return item['question_id'], item['condition'], item.get('repetition', 1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--existing', type=Path, default=Path('judge_extras/c11_deepseek_high'))
    p.add_argument('--answers', type=Path, default=Path('manual_inputs/C11_deepseek_skills/skills_answers.zip'))
    p.add_argument('--metadata', type=Path, default=Path('manual_inputs/C11_deepseek_skills/metadata.json'))
    p.add_argument('--source-segment', type=Path, help='Override original frozen segment path if repository was moved')
    p.add_argument('--out', type=Path, default=Path('judge_extras/c11_deepseek_skills'))
    a = p.parse_args()
    try:
        run(a)
    except (OSError, ValueError, KeyError) as e:
        p.exit(2, f'C11 skills import: {e}\n')


def run(a):
    out = a.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError('Output directory already exists; reuse its imported items for judging.')
    inventory = json.loads((a.existing/'inventory.json').read_text(encoding='utf-8-sig'))
    source = (a.source_segment or Path(inventory['source_judge_segment'])).resolve()
    cfg = json.loads((source/'config.frozen.json').read_text(encoding='utf-8-sig'))
    ds = Dataset(cfg['dataset'])
    meta = json.loads(a.metadata.read_text(encoding='utf-8-sig'))
    previous = defaultdict(dict)
    with (a.existing/'items.jsonl').open(encoding='utf-8-sig') as f:
        for line in f:
            if not line.strip():
                continue
            it = json.loads(line)
            arm = it['variant']
            if arm not in ('no_umt', 'umt') or key(it) in previous[arm]:
                raise ValueError('Unexpected or duplicate observation in previous two-arm import')
            previous[arm][key(it)] = it
    rows = read_answers(a.answers)
    new = {key(row): row for row in rows}
    if len(rows) != len(new):
        raise ValueError('Duplicate observation key in skills input')
    if len(new) != 74 or set(new) != set(previous['no_umt']) or set(new) != set(previous['umt']):
        raise ValueError('The supplied skills keys must match all 74 keys in both existing arms')
    if any(row['state'] != 'succeeded' or not row['answer_text'].strip() for row in rows):
        raise ValueError('Unexpected missing export; inspect the supplied answers before judging')
    expected = {(q['question_id'], c, 1) for q in ds.questions if q['case_id']=='C11'
                for c in (('E1',) if q['abf_stage']=='A' else ('E1','E2','E3'))}
    if set(new) != expected:
        raise ValueError('Question or condition keys differ from the frozen C11 corpus')
    items = []
    for (qid, condition, rep), row in sorted(new.items()):
        base = previous['no_umt'][(qid,condition,rep)]
        question = ds.by_id[qid]
        text = row['answer_text']
        if '<scenario_documents>' in text and 'preceding_analytical_outputs' in text and 'current_question' in text:
            raise ValueError(f'Possible prompt-only export: {qid}/{condition}')
        # Rebuild only answer-dependent fields via the original v103 builder.
        contract = build_judge_request(question, text, ds.judge_sources(qid),
                    ds.for_question(ds.errors, qid), ds.for_question(ds.local_errors, qid),
                    system_prompt=base['contract']['system'])
        contract_dict = asdict(contract)
        criteria = criteria_for(contract)
        for arm in ('no_umt','umt'):
            old = previous[arm][(qid,condition,rep)]
            oc = old['contract']
            if (criteria != old['criteria'] or any(contract_dict[k] != oc[k] for k in ('system','prompt_version','schema_name'))
                    or {k:v for k,v in contract_dict['payload'].items() if k!='candidate_answer'}
                       != {k:v for k,v in oc['payload'].items() if k!='candidate_answer'}):
                raise ValueError(f'Grading contract differs from existing {arm} item {qid}/{condition}')
        parents = []
        for pid in ds.parents.get(qid, ()) if condition != 'E1' else ():
            pc = 'E1' if ds.by_id[pid]['abf_stage']=='A' else 'E3'
            parents.append({'question_id':pid,
                'text':ds.by_id[pid]['expected_answer'] if condition=='E2' else new[(pid,pc,rep)]['answer_text'],
                'basis':'expected_E2_parent_not_verified_actual' if condition=='E2' else 'same_arm_parent_output_not_verified_actual'})
        gid = f'{qid}/{condition}/r{rep}'
        items.append({'item_id':f'c11_deepseek_high_skills::{gid}',
            'source_segment':str(out), 'generation_id':gid, 'study':'c11_deepseek_high',
            'model_id':'deepseek_v4_flash_high_skills', 'model_family':'DeepSeek', 'variant':'skills',
            'case_id':'C11','question_id':qid,'task_id':qid,'stage':question['abf_stage'],
            'condition':condition,'repetition':rep,'answer_text':text,'generation_state':'succeeded',
            'subsets':['colleague','c11','skills'],'chain_ids':base['chain_ids'],
            'contract':contract_dict,'criteria':criteria,
            'baseline':{'judge_id':base['baseline']['judge_id'],'state':'not_started','judgement':None},
            'parent_answers':parents,'context':{'parents':parents},'protocol_alignment_verified':None,
            'external_metadata':meta,'source_entry':row['source_entry'],
            'skill_id_design':meta['skill_assignment_by_question'][qid],
            'output_limit_reached':None,'actual_prompt_available_in_source':False,
            'note':'Skill assignment is documented design, not verified runtime use. Skill text, arm identity and metadata stay outside the judge contract.'})
    out.mkdir(parents=True,exist_ok=True)
    with (out/'items.jsonl').open('w',encoding='utf-8',newline='\n') as f:
        for it in items:
            f.write(json.dumps(it,ensure_ascii=False,allow_nan=False)+'\n')
    summary = {'study':'c11_deepseek_high','variant':'skills','observations':len(items),
        'matched_keys_no_umt':74,'matched_keys_umt':74,
        'by_stage_condition':dict(Counter(x['stage']+'/'+x['condition'] for x in items)),
        'source_judge_segment':str(source),'new_target_api_calls':0,
        'new_judge_items_per_judge':74,'previous_arms_unchanged':True,
        'grading_contract_matches_previous_arms':True,
        'actual_model_configuration_and_skill_inclusion_verified':False}
    write_json(out/'inventory.json',summary)
    write_json(out/'metadata.json',meta)
    print(json.dumps(summary,indent=2))

if __name__=='__main__':
    main()
