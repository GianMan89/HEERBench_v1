#!/usr/bin/env python3
"""Offline supplementary judge analysis and independent human review packets.

No API calls, no changes to run journals, no inferred human labels. Run --help.
CSV files use UTF-8 with BOM for Excel. Scores are fractions; *_pp are percentage
points. Binary disagreement measures always state which judge is the reference.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import html
import itertools
import json
import math
from pathlib import Path
import random
import statistics
import sys


LABELS = {"positive": {"satisfied", "not_satisfied"},
          "local": {"error_present", "error_absent"},
          "inherited": {"error_present", "error_absent"}}
KINDS = tuple(LABELS)
FAIL = {"positive": "not_satisfied", "local": "error_present", "inherited": "error_present"}


def iter_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        for s in f:
            if s.strip():
                yield json.loads(s)


def read_jsonl(path):
    return list(iter_jsonl(path))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_jsonl(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def write_csv(path, rows, fields=None):
    rows = list(rows)
    fields = fields or list(dict.fromkeys(k for r in rows for k in r))
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in r.items()})


def new_dir(path):
    path = Path(path)
    if path.exists() and any(path.iterdir()):
        raise ValueError(f"Output directory is not empty: {path}; use a new directory to preserve earlier results")
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_items(paths):
    items = {}
    shared_text = {}
    for p in paths:
        for item in iter_jsonl(p):
            # Exports repeat the same complete source documents across answers.
            # Keep one in-memory string per exact source, without changing bytes.
            payload = item.get("contract", {}).get("payload", {})
            for source in payload.get("sources", []):
                excerpt = source.get("source_excerpt")
                if isinstance(excerpt, str):
                    source["source_excerpt"] = shared_text.setdefault(excerpt, excerpt)
            if isinstance(item.get("answer_text"), str) and payload.get("candidate_answer") == item["answer_text"]:
                payload["candidate_answer"] = item["answer_text"]
            contract = item.get("contract", {})
            if isinstance(contract.get("system"), str):
                contract["system"] = shared_text.setdefault(contract["system"], contract["system"])
            request = item.get("context", {}).get("generation_request") or {}
            for key in ("system", "prefix"):
                if isinstance(request.get(key), str):
                    request[key] = shared_text.setdefault(request[key], request[key])
            key = item["item_id"]
            if key in items:
                old = items[key]
                if old.get("index_only") or item.get("index_only"):
                    tags = sorted(set(old.get("subsets", [])) | set(item.get("subsets", [])))
                    if old.get("index_only") and not item.get("index_only"):
                        items[key] = item
                    items[key]["subsets"] = tags
                    continue
                for field in ("answer_text", "model_id", "question_id", "condition", "contract"):
                    if old.get(field) != item.get(field):
                        raise ValueError(f"Conflicting item {key}, field {field}")
                old["subsets"] = sorted(set(old.get("subsets", [])) | set(item.get("subsets", [])))
            else:
                items[key] = item
    if not items:
        raise ValueError("No items found")
    return items


def load_ratings(paths):
    ratings = {}
    for p in paths or []:
        for row in iter_jsonl(p):
            row = dict(row)
            row["kind"] = row.get("kind", "").removesuffix("_error")
            key = (row["judge_id"], row["item_id"], row["criterion_id"])
            if key in ratings and ratings[key].get("verdict") != row.get("verdict"):
                # A missing baseline placeholder is not a competing verdict.
                if row.get("verdict") is None:
                    continue
                if ratings[key].get("verdict") is not None:
                    raise ValueError(f"Conflicting ratings for {key}; repeat runs must be analysed using stability")
            ratings[key] = row
    return ratings


def criterion_map(item):
    return {c["criterion_id"]: {**c, "kind": c["kind"].removesuffix("_error")} for c in item["criteria"]}


def family(name):
    low = name.lower()
    for pref, value in (("gpt", "openai"), ("openai", "openai"), ("claude", "anthropic"),
                        ("gemini", "google"), ("gemma", "google"), ("deepseek", "deepseek"),
                        ("qwen", "qwen"), ("kimi", "moonshot"), ("glm", "zai"),
                        ("mistral", "mistral"), ("llama", "meta"), ("nemotron", "nvidia")):
        if low.startswith(pref):
            return value
    return "unknown"


def family_key(value):
    value = str(value).casefold()
    return {"alibaba": "qwen", "zhipu": "zai", "moonshotai": "moonshot"}.get(value, value)


def select_scope(items, scope):
    return {k: v for k, v in items.items() if scope == "all" or scope in v.get("subsets", [])}


def binary_metrics(pairs, kind):
    """Rows (reference label, comparison label); no judge is asserted correct."""
    n = len(pairs)
    a, b = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    agree = sum(x == y for x, y in pairs)
    po = agree / n if n else None
    pe = sum(a[v] * b[v] for v in LABELS[kind]) / n**2 if n else None
    kappa = (po - pe) / (1 - pe) if n and pe < 1 else None
    pos = FAIL[kind]
    tp = sum(x == pos and y == pos for x, y in pairs)
    fp = sum(x != pos and y == pos for x, y in pairs)
    fn = sum(x == pos and y != pos for x, y in pairs)
    tn = n - tp - fp - fn
    return {"n_binary_pairs": n, "agreement": po, "cohen_kappa": kappa,
            "reference_failure_label": pos, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision_vs_reference": tp / (tp + fp) if tp + fp else None,
            "recall_vs_reference": tp / (tp + fn) if tp + fn else None,
            "precision_when_comparison_is_reference": tp / (tp + fn) if tp + fn else None,
            "recall_when_comparison_is_reference": tp / (tp + fp) if tp + fp else None,
            "f1_vs_reference": 2*tp / (2*tp + fp + fn) if 2*tp + fp + fn else None,
            "reference_positive_rate": (tp + fn) / n if n else None,
            "comparison_positive_rate": (tp + fp) / n if n else None}


def average_ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        for k in order[i:j]:
            result[k] = (i + 1 + j) / 2
        i = j
    return result


def rank_metrics(a, b):
    if len(a) < 2:
        return {"spearman": None, "kendall_tau_b": None}
    x, y = average_ranks(a), average_ranks(b)
    xm, ym = statistics.mean(x), statistics.mean(y)
    den = math.sqrt(sum((z-xm)**2 for z in x)*sum((z-ym)**2 for z in y))
    rho = sum((u-xm)*(v-ym) for u, v in zip(x, y))/den if den else None
    concordant = discordant = ties_a = ties_b = 0
    for i, j in itertools.combinations(range(len(a)), 2):
        da, db = a[i]-a[j], b[i]-b[j]
        if da == db == 0:
            continue
        if da == 0:
            ties_a += 1
        elif db == 0:
            ties_b += 1
        elif da*db > 0:
            concordant += 1
        else:
            discordant += 1
    den = math.sqrt((concordant+discordant+ties_a)*(concordant+discordant+ties_b))
    return {"spearman": rho, "kendall_tau_b": (concordant-discordant)/den if den else None}


def answer_score(item, ratings, judge):
    # The baseline scores an answer only when every positive/error check is
    # scorable. Preserve that denominator; criterion agreement is separate.
    for c in item["criteria"]:
        kind = c["kind"].removesuffix("_error")
        row = ratings.get((judge, item["item_id"], c["criterion_id"]), {})
        if row.get("verdict") not in LABELS[kind] or row.get("status") in {"failed", "blocked", "uncertain", "pending", "missing", "unscorable"}:
            return None
    required = [c for c in item["criteria"] if c["kind"] == "positive" and c.get("required", True)]
    labels = [ratings.get((judge, item["item_id"], c["criterion_id"]), {}).get("verdict") for c in required]
    if not labels or any(x not in LABELS["positive"] for x in labels):
        return None
    return sum(x == "satisfied" for x in labels)/len(labels)


def cluster_map(items):
    """Merge questions sharing a chain; never resample individual criteria."""
    parents = {}
    def find(k):
        parents.setdefault(k, k)
        while parents[k] != k:
            parents[k] = parents[parents[k]]
            k = parents[k]
        return k
    for v in items.values():
        q = v["question_id"]
        root = find(q)
        for chain in v.get("chain_ids", v.get("context", {}).get("chain_ids", [])):
            ck = "chain:" + chain
            r = find(ck)
            parents[r] = root
    return {k: (v["case_id"], find(v["question_id"])) for k, v in items.items()}


def macro_scores(observations, frame, weights=None):
    """Equal answers within stage, equal B/F, equal scenarios, equal E1/E2/E3."""
    cells = defaultdict(list)
    for item, sa, sb in observations:
        w = 1 if weights is None else weights.get(item["item_id"], 0)
        if w:
            cells[(item["model_id"], item["case_id"], item["condition"], item["stage"])].append((sa, sb, w))
    means = {}
    for key, vals in cells.items():
        sw = sum(w for _, _, w in vals)
        means[key] = (sum(a*w for a, _, w in vals)/sw, sum(b*w for _, b, w in vals)/sw, len(vals))
    models = sorted({v["model_id"] for v in frame.values()})
    output = []
    for model in models:
        model_items = [x for x in frame.values() if x["model_id"] == model]
        fam = family_key(model_items[0].get("model_family", family(model)))
        needed = {x["case_id"] for x in model_items if x["stage"] in ("B", "F")}
        a_needed = {x["case_id"] for x in model_items if x["stage"] == "A"}
        condition_rows = []
        for cond in ("E1", "E2", "E3"):
            pair_cells = []
            for case in sorted(needed):
                b, f = means.get((model, case, cond, "B")), means.get((model, case, cond, "F"))
                if b is not None and f is not None:
                    pair_cells.append(((b[0]+f[0])/2, (b[1]+f[1])/2, b[2]+f[2]))
            if pair_cells:
                row = {"model_id": model, "model_family": fam, "condition": cond, "stage": "BF",
                       "score_reference": statistics.mean(z[0] for z in pair_cells),
                       "score_comparison": statistics.mean(z[1] for z in pair_cells),
                       "n_cases": len(pair_cells), "expected_cases": len(needed),
                       "n_matched_answers": sum(z[2] for z in pair_cells),
                       "complete_frame": bool(needed) and len(pair_cells) == len(needed)}
                row["expected_answers"] = sum(x["stage"] in ("B", "F") and x["condition"] == cond for x in model_items)
                row["complete_answer_frame"] = row["complete_frame"] and row["n_matched_answers"] == row["expected_answers"]
                row["delta_pp"] = 100*(row["score_comparison"]-row["score_reference"])
                condition_rows.append(row)
                output.append(row)
        if len(condition_rows) == 3 and all(r["complete_frame"] for r in condition_rows):
            a = statistics.mean(r["score_reference"] for r in condition_rows)
            b = statistics.mean(r["score_comparison"] for r in condition_rows)
            output.append({"model_id": model, "model_family": fam, "condition": "mean", "stage": "BF",
                           "score_reference": a, "score_comparison": b, "delta_pp": 100*(b-a),
                           "n_cases": len(needed), "expected_cases": len(needed),
                           "n_matched_answers": sum(r["n_matched_answers"] for r in condition_rows), "complete_frame": True,
                           "expected_answers": sum(r["expected_answers"] for r in condition_rows),
                           "complete_answer_frame": all(r["complete_answer_frame"] for r in condition_rows)})
        aa = [means[(model, case, "E1", "A")] for case in sorted(a_needed) if (model, case, "E1", "A") in means]
        if aa:
            a, b = statistics.mean(x[0] for x in aa), statistics.mean(x[1] for x in aa)
            output.append({"model_id": model, "model_family": fam, "condition": "E1", "stage": "A",
                           "score_reference": a, "score_comparison": b, "delta_pp": 100*(b-a),
                           "n_cases": len(aa), "expected_cases": len(a_needed),
                           "n_matched_answers": sum(x[2] for x in aa), "complete_frame": len(aa) == len(a_needed),
                           "expected_answers": sum(x["stage"] == "A" and x["condition"] == "E1" for x in model_items),
                           "complete_answer_frame": sum(x[2] for x in aa) == sum(x["stage"] == "A" and x["condition"] == "E1" for x in model_items)})
    return output


def quantile(values, p):
    if not values:
        return None
    v = sorted(values)
    x = (len(v)-1)*p
    lo = int(x)
    return v[lo] + (v[min(lo+1, len(v)-1)]-v[lo])*(x-lo)


def bootstrap_scores(observations, frame, n, seed):
    if not n or not observations:
        return {}
    cmap = cluster_map(frame)
    by_case = defaultdict(set)
    for item, _, _ in observations:
        case, c = cmap[item["item_id"]]
        by_case[case].add(c)
    if sum(len(v) for v in by_case.values()) < 2:
        return {}
    by_case = {k: sorted(v) for k, v in by_case.items()}
    rng = random.Random(seed)
    draws = defaultdict(list)
    for _ in range(n):
        counts = {case: Counter(rng.choices(cs, k=len(cs))) for case, cs in by_case.items()}
        weights = {iid: counts.get(case, {}).get(c, 0) for iid, (case, c) in cmap.items()}
        for row in macro_scores(observations, frame, weights):
            if row["complete_frame"]:
                draws[(row["model_id"], row["condition"], row["stage"])].append(row["delta_pp"])
    return {key: {"delta_ci_low_pp": quantile(v, .025), "delta_ci_high_pp": quantile(v, .975),
                  "valid_bootstrap_replicates": len(v)} for key, v in draws.items()}


def compare_data(items, ratings, out, scopes, judge_families=None, bootstrap=0, seed=20261201):
    judges = sorted({k[0] for k in ratings})
    judge_families = judge_families or {}
    cover, pairs, score_rows, rank_rows, excess_rows, disagreements = [], [], [], [], [], []
    common_score_rows, common_coverage, contrasts = [], [], []
    for scope in scopes:
        frame = select_scope(items, scope)
        if not frame:
            continue
        keys = [(iid, cid, c["kind"]) for iid, it in frame.items() for cid, c in criterion_map(it).items()]
        common_binary = {kind: {(iid, cid) for iid, cid, k in keys if k == kind and all(
            ratings.get((j, iid, cid), {}).get("verdict") in LABELS[kind] for j in judges)} for kind in KINDS}
        common_answers = {iid for iid, it in frame.items() if all(answer_score(it, ratings, j) is not None for j in judges)}
        for model in sorted({it["model_id"] for it in frame.values()}):
            expected = [iid for iid, it in frame.items() if it["model_id"] == model]
            common_coverage.append({"scope": scope, "model_id": model, "judges": judges,
                                    "expected_answers": len(expected), "all_judges_scorable_answers": sum(iid in common_answers for iid in expected)})
        for j in judges:
            for kind in KINDS:
                kk = [(iid, cid) for iid, cid, k in keys if k == kind]
                labels = [ratings.get((j, iid, cid), {}).get("verdict") for iid, cid in kk]
                cover.append({"scope": scope, "judge_id": j, "kind": kind, "expected_criteria": len(kk),
                              "binary_labels": sum(v in LABELS[kind] for v in labels),
                              "unscorable_labels": sum(v == "unscorable" for v in labels),
                              "missing_or_failed_labels": sum(v not in LABELS[kind] | {"unscorable"} for v in labels)})
        for ja, jb in itertools.combinations(judges, 2):
            tag = {"scope": scope, "reference_judge": ja, "comparison_judge": jb}
            for kind in KINDS:
                kk = [(iid, cid) for iid, cid, k in keys if k == kind]
                labels = [(ratings.get((ja, iid, cid), {}).get("verdict"), ratings.get((jb, iid, cid), {}).get("verdict")) for iid, cid in kk]
                valid = [(a, b) for a, b in labels if a in LABELS[kind] and b in LABELS[kind]]
                pairs.append({**tag, "denominator": "pairwise_binary_intersection", "kind": kind, "expected_criteria": len(kk), **binary_metrics(valid, kind)})
                joint = [(ratings[(ja, iid, cid)]["verdict"], ratings[(jb, iid, cid)]["verdict"])
                         for iid, cid in sorted(common_binary[kind])]
                pairs.append({**tag, "denominator": "all_judges_binary_intersection", "kind": kind, "expected_criteria": len(kk), **binary_metrics(joint, kind)})
            observations = []
            for item in frame.values():
                a, b = answer_score(item, ratings, ja), answer_score(item, ratings, jb)
                if a is not None and b is not None:
                    observations.append((item, a, b))
            scores = macro_scores(observations, frame)
            for row in macro_scores([x for x in observations if x[0]["item_id"] in common_answers], frame):
                common_score_rows.append({**tag, **row})
            cis = bootstrap_scores(observations, frame, bootstrap, seed)
            for row in scores:
                row.update(cis.get((row["model_id"], row["condition"], row["stage"]), {}))
                score_rows.append({**tag, **row})
            by_model_condition = {(r["model_id"], r["condition"]): r for r in scores if r["stage"] == "BF"}
            for model in sorted({it["model_id"] for it in frame.values()}):
                e1 = by_model_condition.get((model, "E1"))
                if not e1:
                    continue
                for condition in ("E2", "E3"):
                    other = by_model_condition.get((model, condition))
                    if not other or not e1["complete_answer_frame"] or not other["complete_answer_frame"]:
                        continue
                    da = 100*(other["score_reference"]-e1["score_reference"])
                    db = 100*(other["score_comparison"]-e1["score_comparison"])
                    contrasts.append({**tag, "model_id": model, "contrast": condition+"-E1", "reference_effect_pp": da,
                                      "comparison_effect_pp": db, "judge_change_in_effect_pp": db-da,
                                      "sign_reversal": da*db < 0, "either_effect_zero": da == 0 or db == 0})
            means = [r for r in scores if r["stage"] == "BF" and r["condition"] == "mean" and r["complete_answer_frame"]]
            grids = {model: {(it["question_id"], it["condition"], str(it.get("repetition", 1)))
                             for it in frame.values() if it["model_id"] == model and it["stage"] in ("B", "F")}
                     for model in {r["model_id"] for r in means}}
            same_grid = len({frozenset(v) for v in grids.values()}) <= 1
            if not same_grid:
                # A human/calibration subset may give different questions to each
                # model. Such scores do not establish a paired model ranking.
                means = []
            rank_rows.append({**tag, "n_models": len(means), **rank_metrics([r["score_reference"] for r in means], [r["score_comparison"] for r in means]),
                              "models": [r["model_id"] for r in means], "same_question_condition_grid": same_grid})
            for own_judge, sign in ((ja, -1), (jb, 1)):
                own_family = family_key(judge_families.get(own_judge, family(own_judge)))
                own = [sign*r["delta_pp"] for r in means if r["model_family"] == own_family]
                other = [sign*r["delta_pp"] for r in means if r["model_family"] != own_family]
                excess_rows.append({**tag, "judge_of_interest": own_judge, "judge_family": own_family,
                                    "n_own_models": len(own), "n_other_models": len(other),
                                    "own_family_excess_pp": statistics.mean(own)-statistics.mean(other) if own and other and own_family != "unknown" else None,
                                    "interpretation": "Descriptive paired own-family excess, not proof of bias or fairness; equal weight per model."})
        for iid, cid, kind in keys:
            vals = {j: ratings.get((j, iid, cid), {}).get("verdict") for j in judges}
            binary = {v for v in vals.values() if v in LABELS[kind]}
            if len(binary) > 1:
                it = frame[iid]
                disagreements.append({"scope": scope, "item_id": iid, "model_id": it["model_id"], "case_id": it["case_id"],
                                      "question_id": it["question_id"], "condition": it["condition"], "criterion_id": cid,
                                      "kind": kind, "verdicts": vals})
    for name, rows in (("coverage.csv", cover), ("pairwise_agreement.csv", pairs), ("paired_model_scores.csv", score_rows),
                       ("ranking_agreement.csv", rank_rows), ("own_family_excess.csv", excess_rows), ("disagreements.csv", disagreements)):
        write_csv(out/name, rows)
    write_csv(out/"all_judges_common_scores.csv", common_score_rows)
    write_csv(out/"all_judges_common_coverage.csv", common_coverage)
    write_csv(out/"condition_contrasts.csv", contrasts)
    write_json(out/"analysis_notes.json", {
        "judges": judges, "scopes": scopes, "bootstrap_replicates_requested": bootstrap,
        "score_definition": "Required positive criterion fulfilment, averaged within answer; B and F equally, scenarios equally, then E1/E2/E3 equally. A is separate.",
        "paired_denominator": "For each judge pair, use identical answers with every required positive criterion binary under both judges. Missing/unscorable judgments are not zero; counts are reported.",
        "ranking_denominator": "Rank and family-effect summaries require a complete shared required-positive answer frame for each included model. Incomplete models retain descriptive matched scores and coverage counts but do not silently enter the ranking on fewer questions.",
        "agreement": "Pairwise exact criterion agreement and Cohen kappa. Directional failure F1 treats reference_judge as comparator, not ground truth. Undefined metrics are null.",
        "score_scorability": "As in the baseline, any unscorable positive or error criterion makes the entire answer unavailable for score aggregation. Binary criterion agreement can still describe available individual labels.",
        "bootstrap": "Paired connected-chain/component resampling within each observed scenario; criteria in an answer and models/conditions on a component remain together. Intervals condition on these scenarios and observed generations. They are not repeated-generation or cross-scenario generalization intervals. Incomplete bootstrap frames are omitted, with valid replicate counts reported.",
        "inference": "No majority vote or independent-judge assumption. Family excess is descriptive and can reflect quality-dependent rubric interpretation. Stronger bias claims require the independent human comparison.",
        "rarity": "Report failure/error prevalence and confusion counts with kappa/F1. High agreement on rare errors does not establish good detection.",
        "subsets": "Broad, C11, and any human/diagnostic samples are separate populations. Never pool diagnostic-enriched samples into a random-sample accuracy estimate."})
    return {"out": str(out), "judges": judges, "pairwise_rows": len(pairs), "disagreements": len(disagreements)}


def exclusion_keys(paths):
    ids, logical = set(), set()
    def visit(x):
        if isinstance(x, list):
            for y in x:
                visit(y)
        elif isinstance(x, dict):
            for key in ("item_id", "generation_id", "request_id", "task_id"):
                value = x.get(key)
                if isinstance(value, str):
                    ids.add(value)
            if all(k in x for k in ("model_id", "question_id", "condition")):
                logical.add((x["model_id"], x["question_id"], x["condition"], str(x.get("repetition", 1))))
            for value in x.values():
                if isinstance(value, (dict, list)):
                    visit(value)
    for p in paths or []:
        p = Path(p)
        visit(read_jsonl(p) if p.suffix == ".jsonl" else json.loads(p.read_text(encoding="utf-8-sig")))
    return ids, logical


def eligible(item, excluded_ids, excluded_logical, model_cases):
    key = (item["model_id"], item["question_id"], item["condition"], str(item.get("repetition", 1)))
    available = item.get("index_only") or (isinstance(item.get("answer_text"), str) and item.get("contract"))
    return (item.get("generation_state", "succeeded") == "succeeded" and available and item["item_id"] not in excluded_ids
            and item.get("generation_id") not in excluded_ids and key not in excluded_logical
            and (item["model_id"], item["case_id"]) not in model_cases)


def stratified_sample(pool, n, seed):
    strata = defaultdict(list)
    for it in pool:
        strata[(it["case_id"], it["stage"])].append(it)
    if n and n < len(strata):
        raise ValueError(f"Core n must be at least {len(strata)} to cover each case/stage")
    rng = random.Random(seed)
    selected, meta = [], []
    groups = sorted(strata)
    for i, key in enumerate(groups):
        take = n // len(groups) + (i < n % len(groups)) if n else 0
        rows = sorted(strata[key], key=lambda x: x["item_id"])
        if take > len(rows):
            raise ValueError(f"Insufficient fresh answers in {key}: requested {take}, found {len(rows)}")
        picked = rng.sample(rows, take)
        for item in picked:
            selected.append((item, "human_core", {"stratum": list(key), "inclusion_probability": take/len(rows)}))
        meta.append({"case_id": key[0], "stage": key[1], "eligible_answers": len(rows), "selected_answers": take,
                     "inclusion_probability": take/len(rows) if rows else None})
    return selected, meta


def diagnostic_sample(pool, ratings, n, seed):
    if n == 0:
        return []
    judges = sorted({k[0] for k in ratings})
    rating_criteria = defaultdict(dict)
    for (_, iid, cid), row in ratings.items():
        rating_criteria[iid][cid] = row["kind"]
    rng = random.Random(seed)
    order = sorted(pool, key=lambda x: x["item_id"])
    rng.shuffle(order)
    scored = []
    for it in order:
        count = 0
        criteria = it.get("criteria") or [{"criterion_id": cid, "kind": kind} for cid, kind in rating_criteria[it["item_id"]].items()]
        for c in criteria:
            kind = c["kind"].removesuffix("_error")
            labels = {ratings.get((j, it["item_id"], c["criterion_id"]), {}).get("verdict") for j in judges}
            count += len(labels & LABELS[kind]) > 1
        if count:
            scored.append((count, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [(it, "human_diagnostic", {"disagreeing_criteria": score, "selection": "C11 disagreement-enriched, not random validation"}) for score, it in scored[:n]]


def colleague_sample(items, n_pairs, seed, variants):
    pairs = defaultdict(dict)
    for it in items.values():
        variant = it.get("variant")
        if variant not in variants or it.get("generation_state", "succeeded") != "succeeded":
            continue
        key = (it["question_id"], it["condition"], str(it.get("repetition", 1)))
        if variant in pairs[key]:
            raise ValueError(f"Duplicate colleague observation: {key}, {variant}")
        pairs[key][variant] = it
    complete = [(key, val) for key, val in sorted(pairs.items()) if all(v in val for v in variants)]
    if n_pairs > len(complete):
        raise ValueError(f"Requested {n_pairs} colleague pairs, only {len(complete)} complete pairs available")
    rng = random.Random(seed)
    # Cover available A/B/F before filling the paired audit, without looking at scores.
    by_stage = defaultdict(list)
    for row in complete:
        by_stage[row[1][variants[0]]["stage"]].append(row)
    chosen = []
    for stage in sorted(by_stage):
        if len(chosen) < n_pairs:
            chosen.append(rng.choice(by_stage[stage]))
    remaining = [r for r in complete if r not in chosen]
    chosen += rng.sample(remaining, n_pairs-len(chosen))
    return [(it, "human_colleague", {"paired_key": list(key), "selection": "Stage-covered matched UMT audit"})
            for key, vv in chosen for v in variants for it in [vv[v]]]


def escaped(text):
    return html.escape(str(text), quote=True)


def packet_html(order, mapping, title):
    parts = ["<!doctype html><html lang='en'><meta charset='utf-8'><title>"+escaped(title)+"</title>",
             "<style>body{font:16px/1.5 system-ui;max-width:1100px;margin:30px auto;padding:0 20px;color:#17232d}h1,h2{color:#163e58}section{border-top:3px solid #d7e5ef;padding-top:20px;margin-top:35px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6f8;padding:14px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd7df;padding:7px;text-align:left}summary{cursor:pointer;font-weight:600}a{color:#145a88}</style>",
             "<h1>"+escaped(title)+"</h1><p>Assess each criterion independently before seeing any other reviewer or model judge labels. The candidate is unmodified. Use the stated reference policy; accept semantic equivalents, and do not invent unstated content. Positive labels: satisfied / not_satisfied / unscorable. Error labels: error_present / error_absent / unscorable. Record a brief reason and answer line IDs, especially for failures, errors and ambiguity.</p>",
             "<p>These packets deliberately omit generator identity, configuration labels and automated judgments. Formal grading uses the same question, rubric and source material as the automated judges. A separate later chain review may examine parent outputs; do not use that review to silently revise your initial labels.</p>",
             "<nav>"+" · ".join("<a href='#"+escaped(b)+"'>"+escaped(b)+"</a>" for b in order)+"</nav>"]
    for blind in order:
        item = mapping[blind]
        payload = item["contract"]["payload"]
        parts += ["<section id='"+escaped(blind)+"'><h2>"+escaped(blind)+"</h2>",
                  "<h3>Question</h3><pre>"+escaped(payload.get("task", ""))+"</pre><h3>Candidate answer</h3><pre>"]
        for i, line in enumerate(item["answer_text"].splitlines(), 1):
            parts.append((f"L{i}: " if line.strip() else "")+escaped(line)+"\n")
        parts += ["</pre><h3>Reference answer</h3><pre>"+escaped(payload.get("reference_answer", ""))+"</pre>",
                  "<p><b>Reference policy:</b> "+escaped(payload.get("reference_policy", ""))+"</p>",
                  "<h3>Acceptable alternatives</h3><pre>"+escaped("\n".join(payload.get("acceptable_alternatives", [])))+"</pre>",
                  "<h3>Criteria</h3><table><tr><th>ID</th><th>Kind</th><th>Statement</th></tr>"]
        for c in item["criteria"]:
            detail = c.get("text", "")
            if c.get("applicability"):
                detail += "\nApplicability: " + c["applicability"]
            if c["kind"] == "positive":
                detail += "\nRequired: " + str(c.get("required", True))
            parts.append("<tr><td>"+escaped(c["criterion_id"])+"</td><td>"+escaped(c["kind"])+"</td><td>"+escaped(detail)+"</td></tr>")
        parts.append("</table><h3>Sources</h3>")
        for source in payload.get("sources", []):
            title = f"{source.get('source_link_id', '')} | {source.get('document_title', '')} | {source.get('scope', '')} | lines {source.get('line_start', '')}–{source.get('line_end', '')}"
            parts.append("<details><summary>"+escaped(title)+"</summary><pre>"+escaped(source.get("source_excerpt", ""))+"</pre></details>")
        parts.append("</section>")
    return "".join(parts)+"</html>"


def human_prepare(args):
    items = load_items(args.items)
    ratings = load_ratings(args.ratings)
    ids, logical = exclusion_keys(args.old_selection)
    mc = set()
    for s in args.exclude_reviewed_model_case:
        model, sep, case = s.rpartition(":")
        if not sep:
            raise ValueError("--exclude-reviewed-model-case must be MODEL:C11")
        mc.add((model, case))
    pool = [it for it in items.values() if eligible(it, ids, logical, mc) and not it.get("variant")]
    selected, strata = stratified_sample(pool, args.core, args.seed)
    chosen = {x[0]["item_id"] for x in selected}
    diagnostic_pool = [it for it in pool if it["case_id"] == "C11" and it["item_id"] not in chosen]
    selected += diagnostic_sample(diagnostic_pool, ratings, args.diagnostic, args.seed+1)
    if args.colleague_pairs:
        if not args.colleague_items:
            raise ValueError("--colleague-pairs requires --colleague-items")
        colleague_items = load_items(args.colleague_items)
        selected += colleague_sample(colleague_items, args.colleague_pairs, args.seed+2, args.colleague_variants)
    if not selected:
        raise ValueError("No human answers selected")
    if any(it.get("index_only") for it, _, _ in selected):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
        from heerbench.extra_judges import hydrate_items
        hydrated = hydrate_items([it for it, _, _ in selected])
        selected = [(it, old[1], old[2]) for it, old in zip(hydrated, selected)]
    if len({it["item_id"] for it, _, _ in selected}) != len(selected):
        raise ValueError("Human selection contains duplicate answers")
    out = new_dir(args.out)
    shuffled = list(selected)
    random.Random(args.seed+3).shuffle(shuffled)
    mapping, assignments, selected_items = {}, [], []
    for i, (it, subset, detail) in enumerate(shuffled, 1):
        blind = f"{args.blind_prefix}-{i:04d}"
        mapping[blind] = it
        assignments.append({"blind_id": blind, "item_id": it["item_id"], "generation_id": it.get("generation_id"),
                            "model_id": it["model_id"], "question_id": it["question_id"], "case_id": it["case_id"],
                            "stage": it["stage"], "condition": it["condition"], "repetition": it.get("repetition", 1),
                            "sample": subset, **detail})
        selected_items.append({**it, "subsets": sorted(set(it.get("subsets", [])) | {subset})})
    write_jsonl(out/"selected_items.jsonl", selected_items)
    write_json(out/"selection.private.json", {"seed": args.seed, "assignment": assignments, "strata": strata,
                                              "excluded_model_cases": sorted([list(x) for x in mc]),
                                              "excluded_previous_selection_files": [str(p) for p in args.old_selection],
                                              "note": "Coordinator only. These are fresh output labels on an already known corpus; do not call the rubric itself held out."})
    fields = ["blind_id", "criterion_id", "kind", "statement", "verdict", "evidence", "reason", "confidence"]
    for reviewer in (1, 2):
        directory = out/f"reviewer_{reviewer}"
        directory.mkdir()
        order = list(mapping)
        random.Random(args.seed+10+reviewer).shuffle(order)
        rows = [{"blind_id": blind, "criterion_id": c["criterion_id"], "kind": c["kind"], "statement": c.get("text", ""),
                 "verdict": "", "evidence": "", "reason": "", "confidence": ""}
                for blind in order for c in mapping[blind]["criteria"]]
        write_csv(directory/f"reviewer_{reviewer}.csv", rows, fields)
        (directory/"answers.html").write_text(packet_html(order, mapping, f"Independent expert {reviewer}"), encoding="utf-8")
    write_csv(out/"adjudicated.csv", [{"blind_id": blind, "criterion_id": c["criterion_id"], "kind": c["kind"], "statement": c.get("text", ""),
                                     "verdict": "", "evidence": "", "reason": "", "confidence": ""}
                                    for blind in mapping for c in mapping[blind]["criteria"]], fields)
    # This appendix is for a separate post-review propagation audit, not the blinded rating inputs.
    parents = [{"blind_id": blind, "parents": it.get("context", {}).get("parents", [])} for blind, it in mapping.items()]
    write_json(out/"parent_context_AFTER_REVIEW.private.json", parents)
    counts = Counter(subset for _, subset, _ in selected)
    write_json(out/"sample_summary.json", {"answers_per_reviewer": len(selected), "criterion_rows_per_reviewer": sum(len(it["criteria"]) for it, _, _ in selected),
                                          "sample_counts": dict(counts), "requested_core": args.core, "requested_diagnostic": args.diagnostic,
                                          "requested_colleague_pairs": args.colleague_pairs, "strata": strata,
                                          "model_families_in_core": dict(Counter(it.get("model_family", family(it["model_id"])) for it, s, _ in selected if s == "human_core")),
                                          "sampling": "Core is uniform without replacement within case/stage strata, independent of automated scores. It is not forced to be family-balanced. Diagnostics and colleague audit remain separate."})
    (out/"README.md").write_text("""# Two independent human reviews

Send only reviewer_1/ to expert 1 and reviewer_2/ to expert 2. Each folder contains
the same answers, questions, rubric and sources in a different answer order, plus
one blank CSV. Do not send selection.private.json, selected_items.jsonl, model
ratings, the other expert's file, or the later parent-context appendix.

Both experts complete every row independently. Preserve their original files.
First calculate human–human agreement. Only then discuss differences and record
the final decision in adjudicated.csv; do not overwrite the initial judgments.
Two humans have no majority when they disagree. Unresolved cases may remain
unscorable. An automated judge must not break ties in a human reference panel.

The formal packets give the same contract/source context used by the LLM judges.
The parent-context appendix is for a separately labelled subsequent propagation
audit, not for quietly changing the initial rubric comparison.

Core, disagreement-enriched diagnostic and colleague paired samples must be
reported separately. The core is a stratified random sample of the eligible
frame after declared exclusions, not a simple random sample of all criteria.
Count answers and connected question components, not just criterion rows.
Do not tune a judge on these fresh labels and then report the same labels as
held-out validation. Record each expert's qualifications and role in building
the benchmark. Exact answer text is retained even if it accidentally reveals
the generator; record any noticed blinding failure.
""", encoding="utf-8")
    return {"out": str(out), "answers_per_reviewer": len(selected), "sample_counts": dict(counts)}


def human_labels(path, judge, assignments, items, allow_incomplete=False):
    amap = {r["blind_id"]: r["item_id"] for r in assignments}
    expected = {(blind, c["criterion_id"]): c for blind, iid in amap.items() for c in items[iid]["criteria"]}
    found, ratings = set(), {}
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("blind_id"), row.get("criterion_id"))
            if key not in expected or key in found:
                raise ValueError(f"Unknown or duplicate human row in {path}: {key}")
            found.add(key)
            kind = expected[key]["kind"].removesuffix("_error")
            label = row.get("verdict", "").strip()
            if not label and allow_incomplete:
                continue
            if label not in LABELS[kind] | {"unscorable"}:
                raise ValueError(f"Missing or invalid {kind} verdict in {path}: {key}: {label!r}")
            iid = amap[key[0]]
            ratings[(judge, iid, key[1])] = {"judge_id": judge, "item_id": iid, "criterion_id": key[1], "kind": kind,
                                          "verdict": label, "status": "succeeded", "rationale": row.get("reason", ""),
                                          "evidence": row.get("evidence", "")}
    if found != set(expected) and not allow_incomplete:
        raise ValueError(f"Missing {len(set(expected)-found)} human rows in {path}")
    return ratings


def human_compare(args):
    panel = Path(args.panel)
    selection = json.loads((panel/"selection.private.json").read_text(encoding="utf-8"))
    items = load_items([panel/"selected_items.jsonl"])
    assignments = selection["assignment"]
    r1 = human_labels(args.reviewer_1 or panel/"reviewer_1/reviewer_1.csv", "human_1", assignments, items, args.allow_incomplete)
    r2 = human_labels(args.reviewer_2 or panel/"reviewer_2/reviewer_2.csv", "human_2", assignments, items, args.allow_incomplete)
    ratings = {**load_ratings(args.ratings), **r1, **r2}
    consensus = {}
    for key, a in r1.items():
        b = r2.get(("human_2", key[1], key[2]))
        if b and a["verdict"] == b["verdict"]:
            row = {**a, "judge_id": "human_initial_agreement_subset"}
            consensus[(row["judge_id"], key[1], key[2])] = row
    ratings.update(consensus)
    if args.adjudicated:
        ratings.update(human_labels(args.adjudicated, "human_adjudicated", assignments, items, args.allow_incomplete))
    out = new_dir(args.out)
    scopes = sorted({r["sample"] for r in assignments})
    result = compare_data(items, ratings, out, scopes, bootstrap=0)
    write_jsonl(out/"human_ratings.jsonl", [r for k, r in ratings.items() if k[0].startswith("human_")])
    write_json(out/"human_comparison_notes.json", {
        "reference": "Human1 and human2 initial labels remain separate. Initial-agreement subset is explicitly selection-biased toward easy/agreed cases, not the full-panel reference. Human adjudication is a distinct later label set.",
        "comparators": "Pairwise output sorts judge IDs alphabetically; reference_judge/comparison_judge make failure-F1 direction explicit. A judge-vs-human F1 should use the human as reference; see human_reference_metrics.csv.",
        "no_majority": "Two humans cannot provide a majority on disagreement. Do not use an LLM to define the human tie-break.",
        "sampling": "Criterion-level pooled agreement is descriptive of these sampled answers. Core inclusion probabilities are in selection.private.json; balanced strata and enriched samples must not be silently pooled into benchmark-wide accuracy.",
        "uncertainty": "No criterion-binomial confidence intervals are produced. For inference, resample answer/connected-question components preserving all labels in each; rare error counts may not support useful detection intervals."})
    human_ids = sorted({k[0] for k in ratings if k[0].startswith("human_")})
    machine_ids = sorted({k[0] for k in ratings if not k[0].startswith("human_")})
    rows = []
    for scope in scopes:
        frame = select_scope(items, scope)
        for h, j, kind in itertools.product(human_ids, machine_ids, KINDS):
            pairs = []
            for iid, it in frame.items():
                for c in it["criteria"]:
                    if c["kind"].removesuffix("_error") != kind:
                        continue
                    a = ratings.get((h, iid, c["criterion_id"]), {}).get("verdict")
                    b = ratings.get((j, iid, c["criterion_id"]), {}).get("verdict")
                    if a in LABELS[kind] and b in LABELS[kind]:
                        pairs.append((a, b))
            rows.append({"scope": scope, "human_reference": h, "judge_id": j, "kind": kind, **binary_metrics(pairs, kind)})
    write_csv(out/"human_reference_metrics.csv", rows)
    return result


def paired(args):
    items, ratings = load_items(args.items), load_ratings(args.ratings)
    variants = (args.a, args.b)
    matches = defaultdict(dict)
    for item in items.values():
        v = item.get(args.variant_field)
        if v not in variants:
            continue
        key = (item["question_id"], item["condition"], str(item.get("repetition", 1)))
        if v in matches[key]:
            raise ValueError(f"Duplicate observation for paired comparison {key}: {v}")
        matches[key][v] = item
    out = new_dir(args.out)
    rows, missing, answer_rows = [], [], []
    judges = sorted({k[0] for k in ratings})
    for j in judges:
        observations, frame = [], {}
        for key, vv in matches.items():
            if not all(v in vv for v in variants):
                missing.append({"judge_id": j, "question_id": key[0], "condition": key[1], "repetition": key[2], "reason": "unmatched generation", "available_variants": sorted(vv)})
                continue
            a, b = vv[args.a], vv[args.b]
            proxy = {**a, "model_id": "paired_system", "model_family": a.get("model_family", "unknown")}
            frame[proxy["item_id"]] = proxy
            ca = {c["criterion_id"]: c for c in a["criteria"] if c["kind"] == "positive" and c.get("required", True)}
            cb = {c["criterion_id"]: c for c in b["criteria"] if c["kind"] == "positive" and c.get("required", True)}
            if ca != cb:
                raise ValueError(f"Paired answers have different required rubric criteria: {key}")
            sa, sb = answer_score(a, ratings, j), answer_score(b, ratings, j)
            if sa is None or sb is None:
                missing.append({"judge_id": j, "question_id": key[0], "condition": key[1], "repetition": key[2], "reason": "missing/unscorable judgement", "available_variants": sorted(vv)})
            else:
                observations.append((proxy, sa, sb))
                answer_rows.append({"judge_id": j, "question_id": key[0],
                    "condition": key[1], "repetition": key[2], "stage": a["stage"],
                    "variant_reference": args.a, "variant_comparison": args.b,
                    "score_reference": sa, "score_comparison": sb, "delta_pp": 100*(sb-sa),
                    "reference_answer_characters": len(a.get("answer_text") or ""),
                    "comparison_answer_characters": len(b.get("answer_text") or "")})
        cis = bootstrap_scores(observations, frame, args.bootstrap, args.seed)
        for row in macro_scores(observations, frame):
            row.update(cis.get((row["model_id"], row["condition"], row["stage"]), {}))
            rows.append({"judge_id": j, "variant_reference": args.a, "variant_comparison": args.b, **row})
    write_csv(out/"paired_variant_scores.csv", rows)
    write_csv(out/"paired_answer_scores.csv", answer_rows)
    by_stage = defaultdict(list)
    for row in answer_rows:
        by_stage[(row["judge_id"], row["condition"], row["stage"])].append(row)
    write_csv(out/"paired_stage_scores.csv", [
        {"judge_id": key[0], "condition": key[1], "stage": key[2],
         "variant_reference": args.a, "variant_comparison": args.b,
         "matched_scorable_answers": len(values),
         "score_reference": statistics.mean(v["score_reference"] for v in values),
         "score_comparison": statistics.mean(v["score_comparison"] for v in values),
         "delta_pp": statistics.mean(v["delta_pp"] for v in values)}
        for key, values in sorted(by_stage.items())])
    write_csv(out/"unmatched_or_unscorable.csv", missing)
    write_json(out/"paired_notes.json", {"effect": f"{args.b} minus {args.a}; same questions/conditions/repetition and identical positive rubric, per judge.",
        "scope": "C11 within-case ablation only. E3 differences include effects mediated through each condition's own parent answers. They do not isolate a direct UMT effect.",
        "uncertainty": "Optional connected-chain/question bootstrap is conditional on this one scenario and the observed model outputs. It is not across-scenario or repeated-generation uncertainty.",
        "missing": "Scores use complete matched scorable pairs. Missing/unknown exports are not model failures or zero scores.",
        "comparability": "Verify exact same model, high reasoning, prompt/scenario, token budget, tools, sampling and E3 parent handling except the stated UMT manipulation. Unknown metadata limits causal interpretation."})
    return {"out": str(out), "judges": judges, "score_rows": len(rows)}


def repeat_select(args):
    items = load_items(args.items)
    pool = [it for it in items.values() if it.get("generation_state", "succeeded") == "succeeded" and (it.get("contract") or it.get("index_only"))]
    cases = defaultdict(list)
    for it in pool:
        cases[it["case_id"]].append(it)
    rng = random.Random(args.seed)
    chosen = []
    for i, case in enumerate(sorted(cases)):
        take = args.n//len(cases) + (i < args.n % len(cases))
        rows = sorted(cases[case], key=lambda x: x["item_id"])
        if take > len(rows):
            raise ValueError(f"Not enough answers for repeat subset in {case}")
        chosen += rng.sample(rows, take)
    if any(it.get("index_only") for it in chosen):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
        from heerbench.extra_judges import hydrate_items
        chosen = hydrate_items(chosen)
    out = new_dir(args.out)
    write_jsonl(out/"items.jsonl", [{**it, "subsets": sorted(set(it.get("subsets", [])) | {"stability"})} for it in chosen])
    write_json(out/"selection.json", {"seed": args.seed, "answers": len(chosen), "method": "Random within scenario, without using judge scores. First valid production judgement stays the reported observation; repeat is a separate stability audit."})
    return {"out": str(out), "answers": len(chosen)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare = sub.add_parser("compare", help="Paired judge agreement, ranks, score changes and descriptive family effects")
    compare.add_argument("--items", type=Path, nargs="+", required=True)
    compare.add_argument("--ratings", type=Path, nargs="+", required=True)
    compare.add_argument("--out", type=Path, required=True)
    compare.add_argument("--subsets", nargs="+", default=["broad", "c11"])
    compare.add_argument("--judge-family", action="append", default=[], metavar="JUDGE=FAMILY")
    compare.add_argument("--bootstrap", type=int, default=0)
    compare.add_argument("--seed", type=int, default=20261201)
    hp = sub.add_parser("human-prepare", help="Fresh blinded two-expert worksheets; never includes machine verdicts")
    hp.add_argument("--items", type=Path, nargs="+", required=True)
    hp.add_argument("--out", type=Path, required=True)
    hp.add_argument("--old-selection", type=Path, nargs="*", default=[])
    hp.add_argument("--exclude-reviewed-model-case", action="append", default=[])
    hp.add_argument("--core", type=int, default=66)
    hp.add_argument("--diagnostic", type=int, default=0)
    hp.add_argument("--ratings", type=Path, nargs="*", default=[])
    hp.add_argument("--colleague-items", type=Path, nargs="*", default=[])
    hp.add_argument("--colleague-pairs", type=int, default=0)
    hp.add_argument("--colleague-variants", nargs=2, default=["no_umt", "umt"])
    hp.add_argument("--seed", type=int, default=20261201)
    hp.add_argument("--blind-prefix", default="HR", help="Use distinct labels such as CORE, DIAG, UMT for separate packets")
    hc = sub.add_parser("human-compare", help="Compare initial independent human labels and optional later adjudication")
    hc.add_argument("--panel", type=Path, required=True)
    hc.add_argument("--ratings", type=Path, nargs="+", required=True)
    hc.add_argument("--reviewer-1", type=Path)
    hc.add_argument("--reviewer-2", type=Path)
    hc.add_argument("--adjudicated", type=Path)
    hc.add_argument("--allow-incomplete", action="store_true")
    hc.add_argument("--out", type=Path, required=True)
    pair = sub.add_parser("paired", help="Matched no-UMT versus UMT answer scores, separately for each judge")
    pair.add_argument("--items", type=Path, nargs="+", required=True)
    pair.add_argument("--ratings", type=Path, nargs="+", required=True)
    pair.add_argument("--variant-field", default="variant")
    pair.add_argument("--a", default="no_umt")
    pair.add_argument("--b", default="umt")
    pair.add_argument("--bootstrap", type=int, default=0)
    pair.add_argument("--seed", type=int, default=20261201)
    pair.add_argument("--out", type=Path, required=True)
    repeat = sub.add_parser("repeat-select", help="Select an independent repeat-judging audit before seeing verdicts")
    repeat.add_argument("--items", type=Path, nargs="+", required=True)
    repeat.add_argument("--n", type=int, default=22)
    repeat.add_argument("--seed", type=int, default=20261202)
    repeat.add_argument("--out", type=Path, required=True)
    stability = sub.add_parser("stability", help="Compare first and repeated valid judgments without replacing either")
    stability.add_argument("--items", type=Path, nargs="+", required=True)
    stability.add_argument("--first", type=Path, nargs="+", required=True)
    stability.add_argument("--repeat", type=Path, nargs="+", required=True)
    stability.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if any(getattr(args, field, 0) < 0 for field in ("core", "diagnostic", "colleague_pairs", "bootstrap", "n")):
            raise ValueError("Sample sizes and bootstrap count must be nonnegative")
        if args.command == "compare":
            families = {}
            for value in args.judge_family:
                j, sep, f = value.partition("=")
                if not sep or not j or not f:
                    raise ValueError("--judge-family requires JUDGE=FAMILY")
                families[j] = f
            result = compare_data(load_items(args.items), load_ratings(args.ratings), new_dir(args.out), args.subsets, families, args.bootstrap, args.seed)
        elif args.command == "human-prepare":
            result = human_prepare(args)
        elif args.command == "human-compare":
            result = human_compare(args)
        elif args.command == "paired":
            result = paired(args)
        elif args.command == "repeat-select":
            result = repeat_select(args)
        else:
            first, second = load_ratings(args.first), load_ratings(args.repeat)
            aliased = {(j+"@repeat", iid, cid): {**row, "judge_id": j+"@repeat"} for (j, iid, cid), row in second.items()}
            result = compare_data(load_items(args.items), {**first, **aliased}, new_dir(args.out), ["all"])
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.exit(2, f"HEERBench judge analysis: {exc}\n")


if __name__ == "__main__":
    main()
