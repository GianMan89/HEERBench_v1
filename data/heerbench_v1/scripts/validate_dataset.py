"""Non-destructive construction audit using only the Python standard library.

Checks identifiers, graph closure, normalized records, source locators and frozen
source bytes. It does not establish military correctness, entailment, dependency
necessity or translation quality. Those remain expert-review responsibilities.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
MA_CASES = {f"C{i}" for i in range(1, 11)}


def read_rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def original_subset_bytes(path, case_ids):
    """Preserve original JSONL byte spelling and line endings when filtering cases."""
    return b"".join(line for line in Path(path).read_bytes().splitlines(keepends=True)
                    if line.strip() and json.loads(line)["case_id"] in case_ids)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def dependency_key(edge):
    return tuple(sorted(edge["parent_ids"])), edge["child_id"], edge.get("alternative_group", "")


def validate(root=ROOT):
    root = Path(root).resolve()
    errors = []

    def check(value, message):
        if not value:
            errors.append(message)

    def unique(values, label):
        check(len(values) == len(set(values)), label + " contains duplicate identifiers")

    def index(relative, field, label):
        records = read_rows(root / relative)
        unique([row[field] for row in records], label)
        return {row[field]: row for row in records}

    questions = index("reference/questions.jsonl", "question_id", "Questions")
    model_questions = index("model_input/questions.jsonl", "question_id", "Model questions")
    originals = index("provenance/rubric_items.jsonl", "item_uid", "Original MA-Bench items")
    ledger = index("reference/item_ledger.jsonl", "item_uid", "Item ledger")
    cases = index("provenance/cases.jsonl", "case_id", "Scenarios")
    chains = index("reference/chains.jsonl", "chain_id", "Chains")
    dependencies = index("reference/dependencies.jsonl", "dependency_id", "Dependencies")
    criteria = index("reference/criteria.jsonl", "criterion_id", "Criteria")
    sources = index("reference/sources.jsonl", "source_link_id", "Source references")
    inherited = index("reference/error_checks.jsonl", "error_link_id", "Inherited error checks")
    alternatives = index("reference/acceptable_alternatives.jsonl", "alternative_id", "Alternatives")
    local_errors = index("reference/local_error_conditions.jsonl", "local_error_id", "Local error checks")
    memberships = read_rows(root / "reference/chain_memberships.jsonl")
    documents = read_rows(root / "provenance/documents.jsonl")
    doc_ids = [f"{d['case_id']}:D{d['doc_order']:02}" for d in documents]
    unique(doc_ids, "Documents")
    document_map = dict(zip(doc_ids, documents))

    upstream = json.loads((root / "provenance/MA_Bench_MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for upstream_name, local in [("data/cases.jsonl", "cases.jsonl"),
                                 ("data/documents.jsonl", "documents.jsonl"),
                                 ("data/rubric_items.jsonl", "rubric_items.jsonl"),
                                 ("README.md", "MA_Bench_README.md")]:
        path = root / "provenance" / local
        data = original_subset_bytes(path, MA_CASES) if path.suffix == ".jsonl" else path.read_bytes()
        expected = upstream[upstream_name]
        check(len(data) == expected["bytes"] and sha256(data) == expected["sha256"],
              local + " original MA-Bench subset differs from upstream release bytes")
    check(set(originals) == set(ledger), "Original MA-Bench and ledger item universes differ")
    check({x["case_id"] for x in originals.values()} == MA_CASES,
          "Original MA-Bench scenario universe is incomplete")
    check(MA_CASES <= set(cases), "An original MA-Bench scenario is missing")
    check({q["case_id"] for q in questions.values()} == set(cases),
          "Constructed questions and scenario universe differ")
    check(set(model_questions) == set(questions), "Model/evaluator question universes differ")
    for qid, row in model_questions.items():
        check(set(row) == {"question_id", "case_id", "question"}, qid + " model-facing metadata leakage")
        if qid in questions:
            check(row["question"] == questions[qid]["question"] and row["case_id"] == questions[qid]["case_id"],
                  qid + " model/evaluator prompt mismatch")

    for case_id, case in cases.items():
        docs = sorted((d for d in documents if d["case_id"] == case_id), key=lambda d: d["doc_order"])
        visible = [d for d in docs if d.get("model_visible", True)]
        hidden = [d for d in docs if not d.get("model_visible", True)]
        check(len(visible) == case["n_documents"], case_id + " model-visible document count mismatch")
        if "n_evaluator_documents" in case:
            check(len(hidden) == case["n_evaluator_documents"], case_id + " evaluator-document count mismatch")
        check(sum(x["case_id"] == case_id for x in originals.values()) == case["n_rubric_items"],
              case_id + " original MA-Bench item count mismatch")
        packet_path = root / "model_input/packets" / (case_id + ".md")
        packet = packet_path.read_text(encoding="utf-8")
        for doc in visible:
            check(doc["text"] in packet, case_id + " model-visible document missing from packet")
        for doc in hidden:
            check(doc["text"] not in packet, case_id + " evaluator-only solution leaked into model packet")
        if case_id in MA_CASES:
            expected_packet = f"# {case['operation']} — Scenario source packet\n" + "".join(
                f"\n\n## {case_id}:D{d['doc_order']:02} — {d['title']}\n\n{d['text']}\n" for d in visible)
            check(packet == expected_packet, case_id + " MA-Bench packet reconstruction mismatch")
    for doc_id, doc in document_map.items():
        check(doc["case_id"] in cases and type(doc["doc_order"]) is int and doc["doc_order"] > 0,
              doc_id + " invalid scenario/order")
        check(type(doc.get("model_visible", True)) is bool and bool(doc["text"].strip()),
              doc_id + " invalid visibility or empty text")
        if "sha256" in doc:
            check(sha256(doc["text"].encode("utf-8")) == doc["sha256"], doc_id + " text checksum mismatch")

    # Registered native PDFs are preserved exactly, irrespective of historical
    # labels. Release permission is a documented human assertion, not inferred here.
    native_ids = set()
    native_path = root / "provenance/c11/source_registry.json"
    if any(q.get("source_corpus") == "deu_htw9293" for q in questions.values()):
        registry = json.loads(native_path.read_text(encoding="utf-8"))
        unique([r["document_id"] for r in registry], "German source registry")
        for row in registry:
            path = (root / row["relative_file"]).resolve()
            if not path.is_relative_to(root):
                errors.append("German original path escapes dataset")
                continue
            data = path.read_bytes()
            check(len(data) == row["size_bytes"] and sha256(data) == row["sha256"],
                  "Original German PDF integrity mismatch: " + row["document_id"])
        native_items = read_rows(root / "provenance/c11/original_prototype/data/items.jsonl")
        native_ids = {row["item_id"] for row in native_items}

    # Chains and normalized graph must specify the same conjunctive parent sets.
    member = defaultdict(set)
    expected_memberships = set()
    chain_edges = defaultdict(set)
    parents_by_child = {}
    ranks = {"A": 0, "B": 1, "F": 2}
    for chain_id, chain in chains.items():
        check(chain["case_id"] in cases, chain_id + " unknown scenario")
        node_ids = chain["a_ids"] + chain["b_ids"] + chain["f_ids"]
        unique(node_ids, chain_id + " members")
        nodes = set(node_ids)
        adjacency, reverse = defaultdict(set), defaultdict(set)
        for field, stage in [("a_ids", "A"), ("b_ids", "B"), ("f_ids", "F")]:
            check(bool(chain[field]), chain_id + " missing ABF stage " + stage)
            for qid in chain[field]:
                check(qid in questions and questions[qid]["case_id"] == chain["case_id"]
                      and questions[qid]["abf_stage"] == stage, chain_id + " invalid member " + qid)
                member[qid].add(chain_id)
                expected_memberships.add((chain_id, chain["case_id"], qid, stage))
        unique([dependency_key(e) for e in chain["dependencies"]], chain_id + " dependencies")
        for edge in chain["dependencies"]:
            chain_edges[dependency_key(edge)].add(chain_id)
            unique(edge["parent_ids"], chain_id + " parents")
            check(edge["logic"] == "ALL" and bool(edge["parent_ids"]), chain_id + " invalid dependency logic")
            check(edge["child_id"] in nodes and set(edge["parent_ids"]) <= nodes, chain_id + " dependency outside chain")
            check(bool(edge["rationale"].strip()) and bool(edge["counterfactual_test"].strip()),
                  chain_id + " missing dependency rationale")
            for parent in edge["parent_ids"]:
                adjacency[parent].add(edge["child_id"])
                reverse[edge["child_id"]].add(parent)
        for bid in chain["b_ids"]:
            check(bool(reverse[bid] & set(chain["a_ids"])) and bool(adjacency[bid] & set(chain["f_ids"])),
                  chain_id + " assess node lacks an A-to-B-to-F role: " + bid)
        for fid in chain["f_ids"]:
            check(bool(reverse[fid] & set(chain["b_ids"])), chain_id + " conclude node lacks an assess parent: " + fid)
        ancestors = set(chain["f_ids"])
        pending = list(ancestors)
        while pending:
            for parent in reverse[pending.pop()]:
                if parent not in ancestors:
                    ancestors.add(parent)
                    pending.append(parent)
        check(ancestors == nodes, chain_id + " contains a disconnected analytical member")
    actual_memberships = [(x["chain_id"], x["case_id"], x["question_id"], x["stage"]) for x in memberships]
    unique(actual_memberships, "Normalized chain memberships")
    check(set(actual_memberships) == expected_memberships, "Normalized memberships differ from chains")
    unique([dependency_key(e) for e in dependencies.values()], "Normalized dependency relationships")
    check({dependency_key(e) for e in dependencies.values()} == set(chain_edges),
          "Normalized and embedded dependency universes differ")
    for edge_id, edge in dependencies.items():
        unique(edge["parent_ids"], edge_id + " parents")
        unique(edge["chain_ids"], edge_id + " chain identifiers")
        check(set(edge["chain_ids"]) == chain_edges[dependency_key(edge)], edge_id + " chain association mismatch")
        child_id = edge["child_id"]
        check(child_id not in parents_by_child, child_id + " has multiple parent sets")
        parents_by_child[child_id] = set(edge["parent_ids"])
        check(edge["logic"] == "ALL" and bool(edge["parent_ids"]), edge_id + " invalid joint logic")
        check(child_id in questions, edge_id + " unknown child")
        for parent_id in edge["parent_ids"]:
            check(parent_id in questions, edge_id + " unknown parent")
            if parent_id in questions and child_id in questions:
                parent, child = questions[parent_id], questions[child_id]
                check(parent["case_id"] == child["case_id"] == edge["case_id"], edge_id + " cross-scenario dependency")
                check(ranks[parent["abf_stage"]] < ranks[child["abf_stage"]], edge_id + " cyclic/backward dependency")

    expected_criteria, expected_sources, expected_alternatives, expected_errors = {}, Counter(), Counter(), {}
    for qid, question in questions.items():
        check(question["abf_stage"] in ranks, qid + " invalid ABF stage")
        unique(question["chain_ids"], qid + " memberships")
        check(bool(member[qid]) and set(question["chain_ids"]) == member[qid], qid + " orphan/membership mismatch")
        check(bool(question["question"].strip()) and bool(question["expected_answer"].strip()), qid + " blank question/reference")
        check(all(question[k] for k in ["criteria", "source_refs", "acceptable_alternatives", "error_conditions"]),
              qid + " missing scoring/reference component")
        check(question.get("source_fidelity_error_id") in {f"{qid}-E{i}" for i in range(1, len(question["error_conditions"]) + 1)},
              qid + " missing source-fidelity error check")
        if question["case_id"] in MA_CASES:
            expected_status = "explicit" if question["abf_stage"] == "A" else "derived"
        else:
            expected_status = {"A": "explicit", "B": "authoritative_assessment",
                               "F": "authoritative_consequence"}[question["abf_stage"]]
        check(question["source_answer_status"] == expected_status,
              qid + " inconsistent source-answer status")
        if question["abf_stage"] == "A":
            check(qid not in parents_by_child, qid + " identify node has analytical parents")
        else:
            check(qid in parents_by_child, qid + " missing analytical parents")
        unique(question["source_item_uids"], qid + " source items")
        unique(question["lineage_item_uids"], qid + " lineage items")
        if question["case_id"] in MA_CASES:
            check(question.get("source_corpus") == "ma_bench" and question.get("reference_policy") == "criterion_based_exemplar",
                  qid + " MA-Bench source/reference policy mismatch")
            check(bool(question["source_item_uids"]) or question["origin"] == "constructed_companion", qid + " missing MA-Bench provenance")
            check(set(question["original_tiers_by_item"]) == set(question["source_item_uids"]) == set(question["original_adaptation_cases_by_item"]),
                  qid + " inherited per-item metadata keys differ")
            for uid in question["source_item_uids"]:
                item = ledger.get(uid)
                check(item is not None, qid + " unknown original item " + uid)
                if item is not None:
                    check(item["construction_status"] == "RETAINED_IN_CHAIN" and item["original_polarity"] == "positive"
                          and item["case_id"] == question["case_id"] and qid in item["question_ids"], qid + " invalid reciprocal item link " + uid)
                    check(question["original_tiers_by_item"].get(uid) == originals[uid]["tier"]
                          and question["original_adaptation_cases_by_item"].get(uid) == item["screening_case"], qid + " inherited tier/case changed " + uid)
            for uid in question["lineage_item_uids"]:
                check(uid in originals and originals[uid]["case_id"] == question["case_id"]
                      and originals[uid]["polarity"] == "positive" and ledger[uid]["construction_status"] == "RETAINED_IN_CHAIN",
                      qid + " invalid or excluded construction lineage")
        else:
            check(not question["source_item_uids"] and not question["lineage_item_uids"]
                  and not question["original_tiers_by_item"] and not question["original_adaptation_cases_by_item"],
                  qid + " native question incorrectly claims MA-Bench provenance")
            check(question.get("reference_policy") == "authoritative_solution", qid + " native authority policy missing")
            check(set(question.get("original_item_ids", [])) <= native_ids, qid + " unknown native prototype item")
        for criterion in question["criteria"]:
            cid = criterion["criterion_id"]
            check(cid not in expected_criteria, "Repeated embedded criterion " + cid)
            check(type(criterion["required"]) is bool and bool(criterion["text"].strip()), cid + " invalid criterion")
            expected_criteria[cid] = (qid, question["case_id"], question["abf_stage"], criterion["text"], criterion["required"])
        check(any(c["required"] for c in question["criteria"]), qid + " no required positive criterion")
        for ref in question["source_refs"]:
            expected_sources[(qid, question["case_id"], ref["doc_id"], ref["line_start"], ref["line_end"], ref["support"], ref.get("scope", "reference_excerpt"))] += 1
        expected_alternatives.update((qid, text) for text in question["acceptable_alternatives"])
        for i, text in enumerate(question["error_conditions"], 1):
            expected_errors[f"{qid}-E{i}"] = qid, text
    check({cid: (r["question_id"], r["case_id"], r["abf_stage"], r["criterion"], r["required"]) for cid, r in criteria.items()} == expected_criteria,
          "Normalized criteria differ from embedded criteria")
    check(Counter((s["question_id"], s["case_id"], s["doc_id"], s["line_start"], s["line_end"], s["support"], s.get("scope", "reference_excerpt")) for s in sources.values()) == expected_sources,
          "Normalized sources differ from embedded references")
    check(Counter((r["question_id"], r["text"]) for r in alternatives.values()) == expected_alternatives,
          "Normalized alternatives differ from questions")
    check({eid: (r["question_id"], r["text"]) for eid, r in local_errors.items()} == expected_errors,
          "Normalized local errors differ from questions")
    authority_questions = set()
    for sid, source in sources.items():
        doc = document_map.get(source["doc_id"])
        check(doc is not None and source["question_id"] in questions, sid + " unknown document/question")
        if doc is None or source["question_id"] not in questions:
            continue
        check(doc["case_id"] == source["case_id"] == questions[source["question_id"]]["case_id"], sid + " source/question scenario mismatch")
        for source_key, doc_key in [("doc_order", "doc_order"), ("doc_number", "doc_number"),
                                    ("document_title", "title"), ("original_source_file", "source_file")]:
            check(source.get(source_key) == doc.get(doc_key), sid + " source metadata mismatch: " + source_key)
        lines = doc["text"].splitlines()
        start, end = source["line_start"], source["line_end"]
        valid_range = type(start) is int and type(end) is int and 1 <= start <= end <= len(lines)
        check(valid_range, sid + " source range invalid")
        if valid_range:
            check("\n".join(lines[start - 1:end]) == source["source_excerpt"], sid + " source excerpt differs from document")
        check(source["document_sha256"] == sha256(doc["text"].encode("utf-8")), sid + " source checksum mismatch")
        scope = source.get("scope", "reference_excerpt")
        check(scope in {"reference_excerpt", "authoritative_reference"}, sid + " invalid reference scope")
        if not doc.get("model_visible", True):
            check(scope == "authoritative_reference", sid + " evaluator-only source incorrectly labelled visible")
        if scope == "authoritative_reference":
            authority_questions.add(source["question_id"])
    for qid, question in questions.items():
        if question.get("reference_policy") == "authoritative_solution":
            check(qid in authority_questions, qid + " missing authoritative reference source")

    # Original negative requirements apply only to the corresponding MA-Bench case.
    linked = defaultdict(set)
    unique([(e["error_item_uid"], e["question_id"]) for e in inherited.values()], "Inherited error associations")
    for eid, error in inherited.items():
        item = originals.get(error["error_item_uid"])
        check(item is not None and error["question_id"] in questions, eid + " unknown error item/question")
        if item is not None and error["question_id"] in questions:
            check(item["polarity"] == error["original_polarity"] == "negative"
                  and item["case_id"] == error["case_id"] == questions[error["question_id"]]["case_id"], eid + " invalid inherited error mapping")
            check(error["original_item_text"] == item["question"] and error["original_error_presence_condition"] == item["pass_condition"], eid + " original error wording altered")
        check(bool(error["trigger"].strip()) and bool(error["applicability"].strip()), eid + " missing trigger/applicability")
        linked[error["error_item_uid"]].add(error["question_id"])
    statuses = {"BASELINE_EXCLUDED", "RETAINED_IN_CHAIN", "EXCLUDED_CONSTRUCTION", "ERROR_CHECK_LINKED", "ERROR_CHECK_NOT_APPLICABLE"}
    original_fields = ["question", "pass_condition", "fail_condition", "tier", "polarity", "severity", "weight", "step", "step_name", "source_fact", "artifact_anchor", "source_documents"]
    for uid, item in ledger.items():
        original = originals.get(uid)
        if original is None:
            continue
        check(item["case_id"] == original["case_id"] and item["original_item_id"] == original["item_id"], uid + " original identity altered")
        for field in original_fields:
            check(item["original_" + field] == original[field], uid + " original field altered: " + field)
        status = item["construction_status"]
        check(status in statuses, uid + " unknown disposition")
        check(item["screening_decision"] in {"INCLUDE", "EXCLUDE"}, uid + " invalid screening decision")
        expected_role = ("NONE" if item["screening_decision"] == "EXCLUDE" else
                         "TASK_CANDIDATE" if original["polarity"] == "positive" else "ERROR_CHECK_ONLY")
        check(item["screening_role"] == expected_role, uid + " screening role disagrees with polarity/decision")
        if item["screening_decision"] == "INCLUDE":
            check(item["screening_case"] in {"1_EXPLICIT_INFORMATION", "2_ASSESSMENT",
                                              "3_DERIVED_REQUIREMENT", "4_COMPOUND_ANALYTICAL"},
                  uid + " invalid adaptation case")
        else:
            check(not item["screening_case"], uid + " excluded item retains an adaptation case")
        unique(item["question_ids"], uid + " question links")
        unique(item["chain_ids"], uid + " chain links")
        check(set(item["question_ids"]) <= set(questions), uid + " unknown linked question")
        expected_chains = set().union(*(member[qid] for qid in item["question_ids"])) if item["question_ids"] else set()
        check(set(item["chain_ids"]) == expected_chains, uid + " item/chain memberships disagree")
        check(bool(item["construction_rationale"].strip()), uid + " missing disposition rationale")
        check(item["coverage"] in {"full", "partial", "none"}, uid + " invalid coverage")
        if item["coverage"] == "partial":
            check(bool(item["uncovered_content"].strip()), uid + " partial reuse lacks explanation")
        if item["screening_decision"] == "EXCLUDE":
            check(status == "BASELINE_EXCLUDED", uid + " screening exclusion overwritten")
        elif original["polarity"] == "positive":
            check(status in {"RETAINED_IN_CHAIN", "EXCLUDED_CONSTRUCTION"}, uid + " invalid positive-item disposition")
        else:
            check(status in {"ERROR_CHECK_LINKED", "ERROR_CHECK_NOT_APPLICABLE"}, uid + " invalid negative-item disposition")
        if status == "RETAINED_IN_CHAIN":
            check(bool(item["question_ids"]) and item["coverage"] in {"full", "partial"}, uid + " retained item is not evaluated")
            for qid in item["question_ids"]:
                if qid in questions:
                    check(uid in questions[qid]["source_item_uids"], uid + " missing reciprocal provenance")
        elif status in {"BASELINE_EXCLUDED", "EXCLUDED_CONSTRUCTION", "ERROR_CHECK_NOT_APPLICABLE"}:
            check(not item["question_ids"] and not item["chain_ids"] and item["coverage"] == "none", uid + " excluded item remains mapped")
        if original["polarity"] == "negative":
            check(set(item["question_ids"]) == linked[uid], uid + " error links disagree with ledger")
            if status == "ERROR_CHECK_LINKED":
                check(bool(linked[uid]), uid + " linked negative item has no applicable question")

    def counts(case_ids):
        qq = [q for q in questions.values() if q["case_id"] in case_ids]
        dd = [d for d in documents if d["case_id"] in case_ids]
        stages = Counter(q["abf_stage"] for q in qq)
        def subset_count(rows):
            return sum((r["case_id"] if "case_id" in r else questions[r["question_id"]]["case_id"])
                       in case_ids for r in rows)
        return {"scenarios": len(case_ids), "questions": len(qq), "a_questions": stages["A"],
                "b_questions": stages["B"], "f_questions": stages["F"],
                "complete_chains": subset_count(chains.values()), "dependency_sets": subset_count(dependencies.values()),
                "criteria": subset_count(criteria.values()), "model_visible_documents": sum(d.get("model_visible", True) for d in dd),
                "evaluator_only_documents": sum(not d.get("model_visible", True) for d in dd),
                "source_links": subset_count(sources.values()), "error_links": subset_count(inherited.values()),
                "local_error_checks": subset_count(local_errors.values()), "source_fidelity_checks": len(qq),
                "chain_memberships": subset_count(memberships), "shared_questions": sum(len(member[q["question_id"]]) > 1 for q in qq),
                "generation_requests_per_model_repetition": stages["A"] + 3 * (stages["B"] + stages["F"])}

    def verify_counts(row, expected, label):
        aliases = {"source_documents": "model_visible_documents", "evaluator_only_reference_documents": "evaluator_only_documents", "chains": "complete_chains"}
        for key, value in row.items():
            target = aliases.get(key, key)
            if target in expected:
                check(value == expected[target], label + " summary mismatch: " + key)

    summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
    totals = counts(set(cases))
    check({"questions", "complete_chains", "dependency_sets", "criteria"} <= set(summary["totals"]), "Summary missing core totals")
    verify_counts(summary["totals"], totals, "Total")
    check({r["case_id"] for r in summary["scenarios"]} == set(cases), "Summary scenario universe differs")
    for row in summary["scenarios"]:
        verify_counts(row, counts({row["case_id"]}), row["case_id"])
    source_cases = defaultdict(set)
    for question in questions.values():
        source_cases[question["source_corpus"]].add(question["case_id"])
    check({r["source_corpus"] for r in summary["source_groups"]} == set(source_cases), "Summary source-group universe differs")
    for row in summary["source_groups"]:
        selected = source_cases[row["source_corpus"]]
        check(set(row["case_ids"]) == selected, row["source_corpus"] + " summary scenario membership differs")
        verify_counts(row, counts(selected), row["source_corpus"])
    disposition = Counter(x["construction_status"] for x in ledger.values())
    retained = disposition["RETAINED_IN_CHAIN"] + disposition["ERROR_CHECK_LINKED"]
    accounting = {"original_items": len(ledger), "accepted_positive": sum(x["screening_decision"] == "INCLUDE" and x["original_polarity"] == "positive" for x in ledger.values()),
                  "accepted_negative": sum(x["screening_decision"] == "INCLUDE" and x["original_polarity"] == "negative" for x in ledger.values()),
                  "retained_positive": disposition["RETAINED_IN_CHAIN"], "negative_linked": disposition["ERROR_CHECK_LINKED"],
                  "baseline_excluded": disposition["BASELINE_EXCLUDED"], "excluded_positive_consolidation": disposition["EXCLUDED_CONSTRUCTION"],
                  "negative_unapplied": disposition["ERROR_CHECK_NOT_APPLICABLE"], "retained_original_items": retained,
                  "excluded_original_items": len(ledger) - retained,
                  "excluded_consolidation_total": disposition["EXCLUDED_CONSTRUCTION"] + disposition["ERROR_CHECK_NOT_APPLICABLE"],
                  "partially_reused_positive": sum(x["construction_status"] == "RETAINED_IN_CHAIN" and x["coverage"] == "partial" for x in ledger.values())}
    for field, value in accounting.items():
        check(summary["ma_bench_accounting"].get(field) == value, "MA-Bench accounting mismatch: " + field)
    return {"valid": not errors, **totals, "original_ma_bench_items": len(ledger),
            "documents": len(documents), "source_packets_checked": len(cases),
            "source_groups": {name: counts(case_ids) for name, case_ids in sorted(source_cases.items())},
            "ma_bench_accounting": accounting,
            "validation_scope": "Structural consistency and source-specific provenance checks only; no automatic military, entailment or translation validation.",
            "errors": errors}


def extended_validation(root=ROOT):
    """Return errors for programmatic callers without writing any files."""
    return validate(root)["errors"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        report = validate(args.dataset)
    except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
        report = {"valid": False, "errors": [f"Malformed or missing release record: {exc}"]}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(not report["valid"])


if __name__ == "__main__":
    sys.exit(main())
