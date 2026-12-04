"""Compare all three C11 colleague arms using existing judge verdicts, offline.

Uses the original supplementary analysis's strict answer_score and binary_metrics.
Reports each ABF/condition cell separately; bootstrap resamples connected question
components. Duplicate sensitivity excludes suspect keys symmetrically across arms.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import itertools
import json
from pathlib import Path
import random
from statistics import mean

from heerbench_judge_analysis import (load_items, load_ratings, answer_score,
    binary_metrics, cluster_map, criterion_map, LABELS, KINDS, quantile,
    write_csv, write_json, new_dir, iter_jsonl)

JUDGES = ('gpt6_luna_judge','claude_opus5_high','gpt6_astra_high')
ARMS = ('no_umt','umt','skills')
CELLS = [('A','E1')]+[(s,c) for s in ('B','F') for c in ('E1','E2','E3')]
SUSPECT = {('HB-C11-B009','E3'),('HB-C11-F009','E3'),
           ('HB-C11-B002','E1'),('HB-C11-B003','E1')}


def key(it):
    return it['question_id'],it['condition'],str(it.get('repetition',1))


def label_score(it, ratings, j):
    return answer_score(it,ratings,j)


def run(a):
    x=Path(a.extras)
    old=x/'c11_deepseek_high'/'items.jsonl'
    skills=x/'c11_deepseek_skills'/'items.jsonl'
    items=load_items([old,skills])
    rp=[x/f'colleague_{j}'/'ratings.jsonl' for j in JUDGES]
    rp += [x/f'colleague_skills_{j}'/'ratings.jsonl' for j in JUDGES]
    ratings=load_ratings(rp)
    execution_summaries={j:json.loads((x/f'colleague_skills_{j}'/'summary.json').read_text(encoding='utf-8-sig')) for j in JUDGES}
    grouped=defaultdict(dict)
    for it in items.values():
        arm=it.get('variant')
        if arm not in ARMS or arm in grouped[key(it)]:
            raise ValueError('Unexpected or duplicate arm in C11 comparison')
        grouped[key(it)][arm]=it
    if len(grouped)!=74 or any(set(v)!=set(ARMS) for v in grouped.values()):
        raise ValueError('Expected 74 matched keys and three supplied arms')
    # Optional original benchmark comparison: same saved C11 target and judge labels.
    main_items={}
    if a.include_main:
        for it in iter_jsonl(x/'pool'/'items.jsonl'):
            if it.get('case_id')=='C11' and it.get('model_id')=='deepseek_v4_flash':
                k=key(it)
                if k in main_items: raise ValueError('Duplicate original DeepSeek key')
                if k in grouped:
                    main_items[k]={**it,'variant':'own'}
        if not main_items: raise ValueError('No original DeepSeek C11 items in pool/items.jsonl')
        ids={it['item_id'] for it in main_items.values()}
        for file in (x/'pool'/'baseline_ratings.jsonl',x/'opus'/'ratings.jsonl',x/'astra'/'ratings.jsonl'):
            for r in iter_jsonl(file):
                if r['item_id'] in ids:
                    ratings[(r['judge_id'],r['item_id'],r['criterion_id'])]=r
        for k,it in main_items.items():
            grouped[k]['own']=it
            items[it['item_id']]=it
    for k,arms in grouped.items():
        reference=arms['no_umt']
        for it in arms.values():
            if it['criteria']!=reference['criteria'] or it['stage']!=reference['stage']:
                raise ValueError(f'Rubric mismatch across configurations: {k}')
    # Use original grader IDs; reject an accidentally supplied different run.
    for j in JUDGES:
        for arm in ARMS:
            ids={v[arm]['item_id'] for v in grouped.values()}
            if not any(k[0]==j and k[1] in ids for k in ratings):
                raise ValueError(f'No rating records for {j}/{arm}')
    clusters=cluster_map(items)
    component={k:clusters[v['no_umt']['item_id']] for k,v in grouped.items()}
    scores={(k,arm,j):label_score(it,ratings,j) for k,v in grouped.items() for arm,it in v.items() for j in JUDGES}
    out=new_dir(a.out)
    comparisons=[('no_umt','umt'),('no_umt','skills'),('umt','skills')]
    if a.include_main:
        comparisons += [('own',arm) for arm in ARMS]
    # All expected answer cells, with unavailable judgements explicitly identified.
    coverage=[]
    for arm in (*ARMS,*(('own',) if a.include_main else ())):
        for j in JUDGES:
            for s,c in CELLS:
                kk=[k for k,v in grouped.items() if v['no_umt']['stage']==s and k[1]==c]
                statuses=Counter()
                for k in kk:
                    it=grouped[k].get(arm)
                    if it is None: statuses['missing_generation']+=1; continue
                    if scores.get((k,arm,j)) is not None: statuses['scorable']+=1; continue
                    ss={ratings.get((j,it['item_id'],cr['criterion_id']),{}).get('status') for cr in it['criteria']}
                    statuses['failed' if 'failed' in ss else 'unscorable' if 'unscorable' in ss else 'unavailable']+=1
                coverage.append({'variant':arm,'judge_id':j,'stage':s,'condition':c,'planned':len(kk),
                    **{field:statuses[field] for field in ('scorable','failed','unscorable','missing_generation','unavailable')}})
    write_csv(out/'coverage.csv',coverage)

    def report(directory, excluded):
        directory.mkdir(parents=True,exist_ok=True)
        active=[k for k in sorted(grouped) if (k[0],k[1]) not in excluded]
        # One shared component draw per replicate, for all stages and contrasts.
        comps=sorted({component[k] for k in active})
        rng=random.Random(a.seed)
        draws=[Counter(rng.choices(comps,k=len(comps))) for _ in range(a.bootstrap)] if len(comps)>1 else []
        def interval(keys, delta):
            by=defaultdict(list)
            for k,d in zip(keys,delta): by[component[k]].append(d)
            if len(by)<2:
                return {'delta_ci_low_pp':None,'delta_ci_high_pp':None,
                        'valid_bootstrap_replicates':0,'contributing_components':len(by)}
            sums={c:(sum(v),len(v)) for c,v in by.items()}
            vals=[]
            for weights in draws:
                n=sum(weights[c]*v[1] for c,v in sums.items())
                if n: vals.append(sum(weights[c]*v[0] for c,v in sums.items())/n)
            return {'delta_ci_low_pp':quantile(vals,.025),'delta_ci_high_pp':quantile(vals,.975),
                    'valid_bootstrap_replicates':len(vals),'contributing_components':len(by)}
        pair_rows,answer_rows,common=[],[],[]
        def valid(k,arms,judges):
            return all(scores.get((k,arm,j)) is not None for arm in arms for j in judges)
        for s,c in CELLS:
            kk=[k for k in active if grouped[k]['no_umt']['stage']==s and k[1]==c]
            for aa,bb in comparisons:
                for j in JUDGES:
                    for population,jj in [('per_judge',(j,)),('all_judges',JUDGES)]:
                        matched=[k for k in kk if valid(k,(aa,bb),jj)]
                        va=[scores[(k,aa,j)] for k in matched];vb=[scores[(k,bb,j)] for k in matched]
                        delta=[100*(b-a) for a,b in zip(va,vb)]
                        pair_rows.append({'population':population,'judge_id':j,'stage':s,'condition':c,
                            'variant_reference':aa,'variant_comparison':bb,'expected_pairs':len(kk),
                            'matched_scorable_answers':len(matched),'score_reference':mean(va) if va else None,
                            'score_comparison':mean(vb) if vb else None,'delta_pp':mean(delta) if delta else None,
                            **interval(matched,delta)})
                        if population=='per_judge':
                            for k,u,v,d in zip(matched,va,vb,delta):
                                answer_rows.append({'judge_id':j,'question_id':k[0],'condition':c,'repetition':k[2],
                                    'stage':s,'variant_reference':aa,'variant_comparison':bb,
                                    'score_reference':u,'score_comparison':v,'delta_pp':d})
            sets=[('colleague_three_arms',ARMS)]
            if a.include_main: sets.append(('including_own',('own',*ARMS)))
            for frame,arms in sets:
                for j in JUDGES:
                    for population,jj in [('per_judge',(j,)),('all_judges',JUDGES)]:
                        matched=[k for k in kk if valid(k,arms,jj)]
                        for arm in arms:
                            values=[scores[(k,arm,j)] for k in matched]
                            common.append({'frame':frame,'population':population,'judge_id':j,'stage':s,'condition':c,
                                'variant':arm,'expected_keys':len(kk),'matched_keys':len(matched),
                                'criterion_score':mean(values) if values else None})
        write_csv(directory/'paired_stage_scores.csv',pair_rows)
        write_csv(directory/'paired_answer_scores.csv',answer_rows)
        write_csv(directory/'common_stage_scores.csv',common)
        write_json(directory/'paired_notes.json',{'excluded_question_condition_keys':sorted(excluded),
            'bootstrap_requested':a.bootstrap,'seed':a.seed,'connected_components':len(comps),
            'score':'Original strict answer_score; mean within each ABF/condition cell; no B/F aggregation.',
            'intervals':'95% component-bootstrap intervals conditional on C11 and fixed answers; empty draws omitted. Valid draw and contributing component counts retained. Few components limit precision.',
            'missingness':'Pairwise and common-judge intersections exclude missing/unscorable judgements; report their denominators.',
            'interpretation':'Paired descriptive comparison, not a verified controlled ablation. Model settings and actual skill language/insertion/parent inputs are not confirmed; UMT vs skills changes content selection and representation together.'})
    report(out/'main',set())
    report(out/'sensitivity',SUSPECT)
    agreement=[]
    for arm in ARMS:
        for ja,jb in itertools.combinations(JUDGES,2):
            for kind in KINDS:
                pairs=[];common=[];n=0
                for v in grouped.values():
                    it=v[arm]
                    for cid,cr in criterion_map(it).items():
                        if cr['kind']!=kind: continue
                        n+=1
                        vals=[ratings.get((j,it['item_id'],cid),{}).get('verdict') for j in JUDGES]
                        aa=vals[JUDGES.index(ja)];bb=vals[JUDGES.index(jb)]
                        if aa in LABELS[kind] and bb in LABELS[kind]: pairs.append((aa,bb))
                        if all(z in LABELS[kind] for z in vals): common.append((aa,bb))
                for denom,pp in [('pairwise_binary_intersection',pairs),('all_judges_binary_intersection',common)]:
                    agreement.append({'variant':arm,'reference_judge':ja,'comparison_judge':jb,'kind':kind,
                        'denominator':denom,'expected_criteria':n,**binary_metrics(pp,kind)})
    write_csv(out/'judge_agreement.csv',agreement)
    write_json(out/'skills_execution_summaries.json',execution_summaries)
    print(json.dumps({'out':str(out),'external_arms':list(ARMS),'matched_question_condition_keys':74,
        'sensitivity_keys':74-len(SUSPECT),'includes_own':a.include_main,'new_api_calls':0},indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--extras',default='judge_extras')
    p.add_argument('--out',type=Path,default=Path('reports/c11_deepseek_skills'))
    p.add_argument('--bootstrap',type=int,default=1000)
    p.add_argument('--seed',type=int,default=20261201)
    p.add_argument('--include-main',action='store_true',help='Also include already judged original DeepSeek V4 Flash C11 answers')
    a=p.parse_args()
    if a.bootstrap<0:p.error('--bootstrap must be nonnegative')
    try:run(a)
    except (ValueError,KeyError,OSError) as e:p.exit(2,f'C11 skills reporting: {e}\n')

if __name__=='__main__': main()
