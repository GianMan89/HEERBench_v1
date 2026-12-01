"""Small, separate judge experiments over existing answers.

The original study is opened read-only. This module never generates target
answers and never changes its journals, prompts, criteria or decisions.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import signal
import sqlite3
import time

from .config import load_catalog, resolve_endpoint
from .costs import cost_from_usage, estimate_request_cost
from .dataset import Dataset
from .judge import (JudgeRequest, JudgeValidationError, SYSTEM_PROMPT,
                    build_judge_request, build_judge_api_request,
                    judge_output_cap, validate_judgement, score_judgement)
from .locking import exclusive_file_lock
from .providers import ProviderError, build_provider
from .runner import context_check
from .util import project_root, read_jsonl, write_json, write_jsonl

EXCLUDED = {"minimax_m3", "gemini31_pro", "muse_spark13"}


def family(model: str) -> str:
    m = model.casefold()
    for words, name in [(("gpt", "openai"), "OpenAI"), (("claude", "opus", "haiku", "fable"), "Anthropic"),
                        (("gemini", "gemma"), "Google"), (("deepseek",), "DeepSeek"),
                        (("qwen",), "Alibaba"), (("mistral",), "Mistral"), (("glm",), "Zhipu"),
                        (("kimi",), "Moonshot"), (("nemotron",), "NVIDIA"), (("llama", "muse"), "Meta"),
                        (("minimax",), "MiniMax")]:
        if any(w in m for w in words):
            return name
    return "unknown"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _iter_rows(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def _in_subset(item, subsets):
    if isinstance(subsets, str):
        subsets = [subsets]
    return not subsets or bool(set(subsets) & set(item.get("subsets", [])))


def _append(path, value):
    with Path(path).open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n")
        f.flush()


def _write_rows(path, rows):
    """Stream large exports instead of constructing a multi-gigabyte string."""
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    temporary.replace(path)


def _segments(study=None, runs_root="runs", sources=()):
    result = [Path(p).resolve() for p in sources]
    if study:
        root = Path(study)
        if not root.is_dir():
            root = Path(runs_root) / study
        result.extend(p.parent.resolve() for p in sorted((root / "segments").glob("*/manifest.json")))
    result = list(dict.fromkeys(result))
    if not result:
        raise ValueError("No study segments found; supply --study or --source.")
    for p in result:
        if not (p / "journal.sqlite").is_file():
            raise ValueError(f"Missing journal: {p}")
    return result


def _snapshot(path, light=False):
    cfg = _read(path / "config.frozen.json")
    db = sqlite3.connect((path / "journal.sqlite").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN")
        rows = []
        fields = "id,kind,plan,state,attempts" if light else "*"
        for r in db.execute("SELECT " + fields + " FROM tasks ORDER BY rowid"):
            row = dict(r)
            for key in ("plan", "request", "result", "error"):
                row[key] = json.loads(row[key]) if row.get(key) else None
            rows.append(row)
        batches = [dict(r) for r in db.execute("SELECT id,kind,state,handle FROM batches")]
    finally:
        db.close()
    return cfg, read_jsonl(path / "plan.jsonl"), rows, batches


def _include(model_id, models=None, excluded=EXCLUDED):
    return model_id not in excluded and (not models or model_id in models)


def inventory(paths, models=None, excluded=EXCLUDED):
    results = []
    for path in paths:
        cfg, plan, rows, batches = _snapshot(path, light=True)
        gen = {r["id"]: r for r in rows if r["kind"] == "generation"}
        judges = [r for r in rows if r["kind"] == "judge" and r["plan"].get("judge_role") == "primary"]
        by_model = {}
        for mid in sorted({r["model_id"] for r in plan if _include(r["model_id"], models, excluded)}):
            selected = [r for r in plan if r["model_id"] == mid]
            js = [r for r in judges if r["plan"]["model_id"] == mid]
            judged = {r["plan"]["generation_request_id"] for r in js}
            by_model[mid] = {"planned_generations": len(selected),
                "generation": dict(Counter(gen.get(r["request_id"], {}).get("state", "missing") for r in selected)),
                "primary_judge": dict(Counter(r["state"] for r in js)),
                "successful_answers_without_judge_task": sum(gen.get(r["request_id"], {}).get("state") == "succeeded"
                    and r["request_id"] not in judged for r in selected)}
        if by_model:
            batch_info = []
            for b in batches:
                handle = json.loads(b["handle"]) if b["handle"] else {}
                batch_info.append({"id": b["id"], "kind": b["kind"], "journal_state": b["state"],
                                   "provider_batch_id": handle.get("batch_id")})
            results.append({"segment": str(path), "models": by_model, "batches": batch_info})
    return {"segments": results, "excluded_models": sorted(excluded), "api_calls": 0,
            "note": "Read-only journal snapshot; this command does not poll providers."}


def _dataset(cfg):
    path = Path(cfg.get("dataset", ""))
    if not (path / "reference/questions.jsonl").is_file():
        path = project_root() / "data/heerbench_v1"
    return Dataset(path)


def _unpack_request(path, request):
    if not request:
        return None
    result = dict(request)
    for key in ("system", "prefix", "task"):
        blob = result.pop(key + "_blob", None)
        if blob:
            result[key] = (path / "blobs" / blob[:2] / (blob + ".txt")).read_text(encoding="utf-8")
    return result


def criterion_rows(contract):
    p = contract["payload"]
    return ([{"criterion_id": x["criterion_id"], "kind": "positive", "text": x["text"],
              "required": x["required"]} for x in p["positive_criteria"]]
            + [{"criterion_id": x["error_id"], "kind": x["origin"], "text": x["trigger"],
                "required": False, "category": x.get("category"), "applicability": x.get("applicability", "")}
               for x in p["error_checks"]])


def normalize_ratings(item, judge_id, state, judgement=None):
    actual = {}
    for key, field in (("criterion_results", "criterion_id"), ("error_results", "error_id")):
        for x in (judgement or {}).get(key, []):
            actual[x[field]] = x
    for c in item["criteria"]:
        x = actual.get(c["criterion_id"], {})
        yield {"item_id": item["item_id"], "judge_id": judge_id,
               "criterion_id": c["criterion_id"], "kind": c["kind"], "required": c["required"],
               "verdict": x.get("verdict"), "status": state,
               "rationale": x.get("rationale", ""), "basis": x.get("basis"),
               "evidence_ids": x.get("answer_evidence_ids", []),
               "source_link_ids": x.get("source_link_ids", [])}


def _judge_map(rows, cfg, calibration=False):
    result = defaultdict(list)
    for r in rows:
        if r["kind"] == "judge" and r["plan"].get("judge_role") == "primary":
            result[r["plan"]["generation_request_id"]].append(r)
    if calibration:
        for r in rows:
            if (r["kind"] == "judge" and r["plan"].get("judge_role") == "calibration"
                    and r["plan"].get("executor_id") == cfg["judge"]["primary"]
                    and r["plan"].get("judge_repetition", 1) == 1):
                gid = r["plan"]["generation_request_id"]
                if not result[gid]:
                    result[gid].append(r)
    return result


def hydrate_items(items):
    """Load full answer/context only for selected index rows; return a list.

    This keeps the all-answer human sampling frame small. Sources remain read-only.
    """
    result = [dict(x) for x in items]
    by_source = defaultdict(list)
    for item in result:
        if item.get("index_only") or "contract" not in item:
            by_source[item["source_segment"]].append(item)
    for source, selected in by_source.items():
        path = Path(source)
        cfg, plan, rows, _ = _snapshot(path)
        ds = _dataset(cfg)
        by_id = {r["id"]: r for r in rows}
        plans = {p["request_id"]: p for p in plan}
        judges = _judge_map(rows, cfg, any(x.get("calibration_split") for x in selected))
        for item in selected:
            gid, qid = item["generation_id"], item["question_id"]
            p = plans[gid]
            if p["question_id"] != qid or p["model_id"] != item["model_id"]:
                raise ValueError(f"Index metadata differs from source answer {gid}")
            g = by_id.get(gid, {})
            state = g.get("state", "missing")
            text = (g.get("result") or {}).get("text") if state == "succeeded" else None
            js = judges.get(gid, [])
            if len(js) > 1:
                raise ValueError(f"Multiple primary judges for {gid}; select intended source.")
            j = js[0] if js else None
            if j and j["plan"].get("judge_contract_blob"):
                key = j["plan"]["judge_contract_blob"]
                contract = _read(path / "blobs" / key[:2] / (key + ".txt"))
            else:
                contract = asdict(build_judge_request(ds.by_id[qid], text if text is not None else "",
                    ds.judge_sources(qid), ds.for_question(ds.errors, qid), ds.for_question(ds.local_errors, qid),
                    system_prompt=cfg.get("judge_system", SYSTEM_PROMPT)))
            if text is not None and contract["payload"]["candidate_answer"] != text:
                raise ValueError(f"Stored judge answer differs from generation {gid}.")
            parents = []
            for pid in p.get("parent_request_ids", []):
                parent = by_id.get(pid, {})
                parents.append({"generation_id": pid, "question_id": parent.get("plan", {}).get("question_id"),
                                "state": parent.get("state", "missing"),
                                "text": (parent.get("result") or {}).get("text")})
            if p["condition"] == "E2":
                parents = [{"question_id": pid, "state": "reference", "text": ds.by_id[pid]["expected_answer"]}
                           for pid in p.get("parent_question_ids", [])]
            item.update(index_only=False, answer_text=text, generation_state=state,
                contract=contract, criteria=criterion_rows(contract),
                context={"generation_request": _unpack_request(path, g.get("request")), "parents": parents},
                baseline={"judge_id": j["plan"]["executor_id"] if j else cfg["judge"]["primary"],
                          "state": j["state"] if j else "not_started",
                          "judgement": (j["result"] or {}).get("judgement") if j else None})
    return result


def export_items(paths, out, *, scope="union", seed=10321, models=None,
                 excluded=EXCLUDED, selection_file=None, index_only=False):
    """Select from the planned question grid, never from scores or successes."""
    out = Path(out).resolve()
    if (out / "items.jsonl").exists():
        raise ValueError("items.jsonl already exists; use another output directory to keep the selection fixed.")
    snapshots = [(p, *_snapshot(p, light=True)) for p in paths]
    all_plan = [r for _, _, plan, _, _ in snapshots for r in plan if _include(r["model_id"], models, excluded)]
    if not all_plan:
        raise ValueError("No included target models in the chosen sources.")
    units = [(r["model_id"], r["repetition"], r["condition"], r["question_id"]) for r in all_plan]
    if len(units) != len(set(units)):
        raise ValueError("Sources contain duplicate target observations; select each original generation segment only once.")
    assigned = {}
    if selection_file:
        selection = _read(selection_file)
        assigned = {r["task_id"]: r for r in selection["assignment"]}
        broad = set()
    else:
        rng = random.Random(seed)
        broad = set()
        # Use all models' planned question intersection, irrespective of outcome.
        model_questions = defaultdict(set)
        for row in all_plan:
            model_questions[row["model_id"]].add((row["case_id"], row["abf_stage"], row["question_id"], row["condition"]))
        common = set.intersection(*model_questions.values())
        cases = sorted({r["case_id"] for r in all_plan})
        for case in cases:
            for stage in ("A", "B", "F"):
                conditions = ("E1",) if stage == "A" else ("E1", "E2", "E3")
                candidates = sorted({qid for c, s, qid, cond in common if c == case and s == stage
                                     and all((case, stage, qid, x) in common for x in conditions)})
                if not candidates:
                    raise ValueError(f"No matched planned question for {case}/{stage}; specify compatible source runs.")
                broad.add(rng.choice(candidates))
    items = []
    for path, cfg, plan, rows, _ in snapshots:
        ds = _dataset(cfg)
        by_id = {r["id"]: r for r in rows}
        judge_map = _judge_map(rows, cfg, bool(selection_file))
        for p in plan:
            gid, mid, qid = p["request_id"], p["model_id"], p["question_id"]
            if not _include(mid, models, excluded):
                continue
            subsets = (["calibration"] if gid in assigned else []) if selection_file else (
                (["broad"] if qid in broad else []) + (["c11"] if p["case_id"] == "C11" else []))
            if (not selection_file and scope == "all"):
                subsets.append("all")
            if not subsets or (not selection_file and scope not in {"union", "all"} and scope not in subsets):
                continue
            g = by_id.get(gid, {})
            gstate = g.get("state", "missing")
            js = judge_map.get(gid, [])
            if len(js) > 1:
                raise ValueError(f"Multiple primary judge rows for {gid}; choose the intended baseline explicitly.")
            j = js[0] if js else None
            item = {"item_id": path.name + "::" + gid, "source_segment": str(path), "generation_id": gid,
                    "model_id": mid, "model_family": family(mid), "case_id": p["case_id"],
                    "question_id": qid, "task_id": qid, "stage": p["abf_stage"],
                    "condition": p["condition"], "repetition": p["repetition"],
                    "generation_state": gstate, "subsets": subsets, "index_only": True,
                    "chain_ids": [c["chain_id"] for c in ds.chains if qid in ds.chain_nodes(c["chain_id"])],
                    "baseline": {"judge_id": j["plan"]["executor_id"] if j else cfg["judge"]["primary"],
                                 "state": j["state"] if j else "not_started"}}
            if gid in assigned:
                item["calibration_split"] = assigned[gid]["split"]
                item["blind_answer_id"] = assigned[gid]["blind_answer_id"]
                item["subsets"].append("calibration_" + assigned[gid]["split"])
            items.append(item)
    if len({x["item_id"] for x in items}) != len(items):
        raise ValueError("Duplicate item IDs across sources; use original generation sources once.")
    if assigned and {x["generation_id"] for x in items} != set(assigned):
        raise ValueError("The supplied source runs do not cover the original calibration assignment.")
    if not index_only:
        items = hydrate_items(items)
    items.sort(key=lambda x: (x["case_id"], x["question_id"], x["condition"], x["model_id"], x["repetition"]))
    out.mkdir(parents=True, exist_ok=True)
    _write_rows(out / "items.jsonl", items)
    if not index_only:
        _write_rows(out / "baseline_ratings.jsonl", (r for item in items for r in normalize_ratings(
            item, item["baseline"]["judge_id"], item["baseline"]["state"], item["baseline"].get("judgement"))))
    summary = {"scope": "calibration" if assigned else scope, "seed": seed, "items": len(items), "index_only": index_only,
        "models": sorted({x["model_id"] for x in items}), "broad_question_ids": sorted(broad),
        "per_model": {m: {"selected": sum(x["model_id"] == m for x in items),
            "available": sum(x["model_id"] == m and x["generation_state"] == "succeeded" for x in items),
            "broad": sum(x["model_id"] == m and "broad" in x["subsets"] for x in items),
            "c11": sum(x["model_id"] == m and "c11" in x["subsets"] for x in items)}
            for m in sorted({x["model_id"] for x in items})},
        "generation_states": dict(Counter(x["generation_state"] for x in items)),
        "sources": [str(x) for x in paths], "excluded_models": sorted(excluded),
        "created_utc": _now(), "new_generation_requests": 0,
        "note": "Selection uses planned questions; unavailable answers remain missing. Baseline decisions are copied unchanged."}
    write_json(out / "selection.json", summary)
    return summary


def configure(catalog_path, model_ids, out, effort="high", output_tokens=32768, luna_source=None):
    out = Path(out)
    if output_tokens < 1:
        raise ValueError("Output token budget must be positive.")
    if out.exists():
        raise ValueError("Config already exists; keep it or choose a new path.")
    catalog = load_catalog(catalog_path)
    known = {**catalog["models"], **catalog.get("judges", {})}
    if luna_source:
        frozen = _read(Path(luna_source) / "config.frozen.json")
        luna = next(m for m in frozen["judge_models"] if m["id"] == frozen["judge"]["primary"])
        if luna.get("model") != "gpt-6-luna":
            raise ValueError("The selected source does not use GPT-6 Luna as primary judge.")
        known["gpt6_luna_judge"] = luna
    configs = {}
    for mid in model_ids:
        if mid not in known:
            raise ValueError(f"Unknown catalogue model: {mid}")
        m = deepcopy(known[mid])
        if not m.get("enabled", True):
            raise ValueError(f"Disabled catalogue model: {mid}")
        params = m.setdefault("parameters", {})
        # Luna's validated profile stays exactly medium/16384.
        if mid == "gpt6_luna_judge":
            jid = mid
        else:
            jid = mid + "_" + effort
            if m["kind"] == "openai_responses":
                params.setdefault("reasoning", {})["effort"] = effort
            elif m["kind"] == "anthropic":
                params["thinking"] = {"type": "adaptive"}
                params.setdefault("output_config", {})["effort"] = effort
            elif m["kind"] == "gemini":
                params.setdefault("generationConfig", {}).setdefault("thinkingConfig", {})["thinkingLevel"] = effort.upper()
            elif m["kind"] == "openai_compatible":
                params.setdefault("reasoning", {})["effort"] = effort
            else:
                raise ValueError(f"Unsupported judge adapter for {mid}")
            m["judge_output_tokens"] = min(output_tokens, m.get("max_output_tokens", output_tokens))
        m["id"] = jid
        m["source_model_id"] = mid
        m["model_family"] = family(mid)
        m["credential_root"] = str(project_root())
        configs[jid] = m
    result = {"judges": configs, "purpose": "independent sensitivity and validation study",
              "transport": "standard", "max_attempts": 3,
              "note": "Profiles are copied from the local catalogue. Confirm account/model support with the small pilot before bulk execution."}
    write_json(out, result)
    return {"path": str(out), "judges": list(configs)}


def _history(path):
    """A partial last line means interruption, not permission to lose prior work."""
    return list(_iter_rows(path)) if path.exists() else []


def merge_items(files, out):
    """Unite scopes before API execution so each judge grades each answer once."""
    out = Path(out)
    if (out / "items.jsonl").exists():
        raise ValueError("Merged items already exist; use a new output directory.")
    merged = {}
    for file in files:
        for item in _iter_rows(file):
            if item.get("index_only"):
                raise ValueError("Merge full selected items, not the all-answer metadata frame. Hydrate selected rows first.")
            iid = item["item_id"]
            if iid in merged:
                previous = merged[iid]
                if (previous["contract"] != item["contract"] or previous["answer_text"] != item["answer_text"]
                        or previous["model_id"] != item["model_id"] or previous["generation_id"] != item["generation_id"]):
                    raise ValueError(f"Different answer/contract under shared item ID: {iid}")
                previous["subsets"] = sorted(set(previous.get("subsets", [])) | set(item.get("subsets", [])))
                for key, value in item.items():
                    if key not in previous:
                        previous[key] = value
            else:
                merged[iid] = item
    out.mkdir(parents=True, exist_ok=True)
    rows = list(merged.values())
    _write_rows(out / "items.jsonl", rows)
    def baseline():
        for item in rows:
            b = item.get("baseline", {})
            if b:
                yield from normalize_ratings(item, b["judge_id"], b["state"], b.get("judgement"))
    _write_rows(out / "baseline_ratings.jsonl", baseline())
    summary = {"items": len(rows), "tags": dict(Counter(t for x in rows for t in x.get("subsets", []))),
               "sources": [str(x) for x in files], "new_target_generation_requests": 0}
    write_json(out / "selection.json", summary)
    return summary


def estimate(items_file, config_file, judge_id, subset=None, expected_output_tokens=3000):
    from decimal import Decimal
    model = _read(config_file)["judges"][judge_id]
    n, cost, cap_cost, unknown, contexts = 0, Decimal(0), Decimal(0), 0, 0
    for item in _iter_rows(items_file):
        if item["generation_state"] != "succeeded" or not _in_subset(item, subset):
            continue
        contract = JudgeRequest(**item["contract"])
        req = build_judge_api_request(contract, item["generation_id"], model["model"], judge_output_cap(contract, model))
        check = context_check(req, model)
        est = estimate_request_cost(check["input_estimate"], expected_output_tokens, model.get("pricing", {}), "standard")
        cap = estimate_request_cost(check["input_estimate"], req.max_output_tokens, model.get("pricing", {}), "standard")
        n += 1
        contexts += not check["fits_estimate"]
        if est.total_usd is None or cap.total_usd is None:
            unknown += 1
        else:
            cost += Decimal(est.total_usd)
            cap_cost += Decimal(cap.total_usd)
    return {"judge_id": judge_id, "eligible_items": n, "expected_output_tokens_per_item": expected_output_tokens,
            "estimated_cost_usd_no_cache_no_retries": str(cost) if not unknown else None,
            "output_cap_scenario_cost_usd": str(cap_cost) if not unknown else None,
            "unknown_price_items": unknown, "context_estimate_failures": contexts,
            "note": "Estimates use local catalogue prices, estimated input tokens, no cache discounts and one attempt. Output-cap scenario is not a hard upper bound or invoice."}


def run_judge(items_file, config_file, judge_id, out, *, concurrency=3, max_items=None,
              subset=None, retry_failed=False, retry_uncertain=False, replicate=1, reset_failed=False):
    if concurrency < 1 or replicate < 1 or (max_items is not None and max_items < 1):
        raise ValueError("Concurrency, repetitions and item limits must be positive.")
    items = [x for x in _iter_rows(items_file) if _in_subset(x, subset)]
    if len({x["item_id"] for x in items}) != len(items):
        raise ValueError("Input items contain duplicates.")
    config = _read(config_file)
    model = resolve_endpoint(config["judges"][judge_id])
    effective_id = judge_id if replicate == 1 else judge_id + f"_repeat{replicate}"
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    settings = {"judge_id": effective_id, "model": model, "replicate": replicate,
                "items_path": str(Path(items_file).resolve()), "subset": subset,
                "max_attempts": 3, "transport": "standard"}
    with exclusive_file_lock(out / "judge.lock", "Another process is writing these judge results"):
        frozen = out / "settings.json"
        if frozen.exists() and _read(frozen) != settings:
            raise ValueError("This output directory belongs to different judge settings/items; choose another directory.")
        write_json(frozen, settings)
        events_path = out / "attempts.jsonl"
        answer_path = out / "answers.jsonl"
        history = _history(events_path)
        answers = {r["item_id"]: r for r in _history(answer_path)}
        starts, finishes = Counter(), Counter()
        reset_ids = set()
        for event in history:
            if event["event"] == "started": starts[event["item_id"]] += 1
            elif event["event"] == "finished":
                finishes[event["item_id"]] += 1
                # The finished event is written first. Recover its response if
                # interruption happened before the convenience answers file.
                if event.get("result"):
                    answers[event["item_id"]] = event["result"]
            elif event["event"] == "reset_failed":
                iid = event["item_id"]
                starts[iid] = finishes[iid] = 0
                reset_ids.add(iid)
                answers[iid] = event["result"]
        for item_id in starts:
            if starts[item_id] > finishes[item_id]:
                row = {"item_id": item_id, "judge_id": effective_id, "status": "uncertain",
                       "attempts": starts[item_id], "error": {"kind": "interrupted_submission",
                       "message": "Prior request has no recorded result; it may have been charged."}, "time": _now()}
                answers[item_id] = row
                _append(answer_path, row)
                # Reconcile the interrupted log locally once; no provider request here.
                for n in range(finishes[item_id], starts[item_id]):
                    _append(events_path, {"event": "finished", "item_id": item_id,
                        "attempt": n + 1, "time": _now(), "result": row})
        # One explicit technical recovery pass per failed item. Keep the old
        # attempt events (including cost) but restart the active attempt budget.
        if reset_failed:
            n_reset = 0
            for item in items:
                iid = item["item_id"]
                old = answers.get(iid, {})
                if (item["generation_state"] != "succeeded" or
                        old.get("status") != "failed" or iid in reset_ids):
                    continue
                if old.get("judgement") is not None:
                    raise ValueError(f"Failed item has a stored judgement: {iid}")
                row = {"item_id": iid, "judge_id": effective_id,
                       "status": "pending", "attempts": 0, "time": _now()}
                _append(events_path, {"event": "reset_failed", "item_id": iid,
                        "judge_id": effective_id, "time": _now(),
                        "previous_attempts": starts[iid],
                        "reason": "Explicit technical recovery; fresh attempt budget",
                        "result": row})
                _append(answer_path, row)
                starts[iid] = finishes[iid] = 0
                reset_ids.add(iid)
                answers[iid] = row
                n_reset += 1
            print(f"Requeued failed judgements: {n_reset}", flush=True)
        pending = []
        for item in items:
            iid = item["item_id"]
            if item["generation_state"] != "succeeded":
                if iid not in answers:
                    row = {"item_id": iid, "judge_id": effective_id, "status": "generation_unavailable", "attempts": 0}
                    _append(answer_path, row)
                    answers[iid] = row
                continue
            state = answers.get(iid, {}).get("status")
            if state in {"succeeded", "unscorable", "generation_unavailable"}:
                continue
            if state == "uncertain" and not retry_uncertain:
                continue
            if state == "failed" and not retry_failed:
                continue
            if starts[iid] >= 3:
                continue
            pending.append(item)
        if max_items is not None:
            pending = pending[:max_items]
        provider = build_provider(model)
        stopped = False
        old_handler = signal.getsignal(signal.SIGINT)

        def stop(signum, frame):
            nonlocal stopped
            stopped = True
            print("Stopping new requests; waiting for in-flight results to be saved.", flush=True)

        def submit_one(item, attempt):
            contract = JudgeRequest(**item["contract"])
            request = build_judge_api_request(contract, "extra-" + str(attempt) + "-" + item["generation_id"],
                                              model["model"], judge_output_cap(contract, model))
            response = None
            try:
                check = context_check(request, model)
                if not check["fits_estimate"]:
                    raise ProviderError("context", "Complete judge input exceeds configured context estimate")
                response = provider.generate(request)
                judgement = validate_judgement(response.text, contract)
                score = score_judgement(judgement, contract)
                return {"status": score["judge_status"], "judgement": judgement, "score": score,
                        "response": response.to_dict(), "retryable": False}
            except JudgeValidationError as exc:
                return {"status": "pending" if attempt < 3 else "failed", "retryable": attempt < 3,
                        "error": {"kind": "judge_protocol_error", "message": str(exc)},
                        "response": response.to_dict() if response else None}
            except ProviderError as exc:
                retry = exc.retryable and not exc.submission_uncertain and attempt < 3
                return {"status": "uncertain" if exc.submission_uncertain else "pending" if retry else "failed",
                        "retryable": retry, "retry_after": exc.retry_after, "error": exc.to_dict()}
            except Exception as exc:
                # An unclassified exception after network execution may have spent tokens.
                return {"status": "uncertain", "retryable": False,
                        "error": {"kind": type(exc).__name__, "message": str(exc)}}

        queue = [(item, 0.0) for item in pending]
        done_count = 0
        signal.signal(signal.SIGINT, stop)
        try:
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                inflight = {}
                while (queue and not stopped) or inflight:
                    now = time.monotonic()
                    ready = [x for x in queue if x[1] <= now]
                    while ready and len(inflight) < concurrency and not stopped:
                        entry = ready.pop(0)
                        queue.remove(entry)
                        item = entry[0]
                        starts[item["item_id"]] += 1
                        attempt = starts[item["item_id"]]
                        _append(events_path, {"event": "started", "time": _now(), "item_id": item["item_id"],
                                             "judge_id": effective_id, "attempt": attempt})
                        inflight[pool.submit(submit_one, item, attempt)] = (item, attempt)
                    if not inflight:
                        if queue and not stopped:
                            time.sleep(min(1.0, max(0.01, min(x[1] for x in queue) - time.monotonic())))
                        continue
                    completed, _ = wait(inflight, timeout=0.5, return_when=FIRST_COMPLETED)
                    for future in completed:
                        item, attempt = inflight.pop(future)
                        result = future.result()
                        if result.get("response"):
                            result["cost"] = cost_from_usage(result["response"]["usage"], model.get("pricing", {}), "standard").to_dict()
                        row = {"item_id": item["item_id"], "judge_id": effective_id, "attempts": attempt,
                               "time": _now(), **result}
                        _append(events_path, {"event": "finished", "time": _now(), "item_id": item["item_id"],
                                             "attempt": attempt, "result": row})
                        _append(answer_path, row)
                        answers[item["item_id"]] = row
                        if result.get("retryable") and not stopped:
                            delay = result.get("retry_after")
                            delay = float(delay) if delay is not None else min(60, 2 ** attempt)
                            queue.append((item, time.monotonic() + delay))
                        else:
                            done_count += 1
                        print(f"{effective_id} {done_count}/{len(pending)} | {item['model_id']} {item['question_id']} "
                              f"{item['condition']} {row['status']} (attempt {attempt})", flush=True)
        finally:
            signal.signal(signal.SIGINT, old_handler)
            provider.close()
            ratings = []
            for item in items:
                r = answers.get(item["item_id"], {})
                ratings.extend(normalize_ratings(item, effective_id, r.get("status", "not_started"), r.get("judgement")))
            _write_rows(out / "ratings.jsonl", ratings)
        from decimal import Decimal
        cost_rows = [e["result"].get("cost") for e in _history(events_path)
                     if e["event"] == "finished" and e.get("result", {}).get("response")]
        known_cost = sum((Decimal(c["known_subtotal_usd"]) for c in cost_rows if c), Decimal(0))
        unknown_cost = sum(not c or not c.get("complete") for c in cost_rows)
        unresolved_requests = sum(r.get("status") == "uncertain" for r in answers.values())
        summary = {"judge_id": effective_id, "items": len(items),
                   "states": dict(Counter(answers.get(x["item_id"], {}).get("status", "not_started") for x in items)),
                   "new_target_generation_requests": 0, "stopped": stopped,
                   "observed_token_list_price_known_subtotal_usd": str(known_cost),
                   "cost_complete": unknown_cost == 0 and unresolved_requests == 0,
                   "responses_with_incomplete_cost": unknown_cost, "uncertain_requests": unresolved_requests,
                   "cost_note": "Includes invalid returned attempts; reconcile uncertain calls and catalogue prices with provider billing."}
        write_json(out / "summary.json", summary)
        return summary


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inventory", "export"):
        p = sub.add_parser(name)
        p.add_argument("--study")
        p.add_argument("--runs-root", default="runs")
        p.add_argument("--source", action="append", default=[])
        p.add_argument("--models", nargs="+")
        p.add_argument("--exclude", nargs="+", default=sorted(EXCLUDED))
        if name == "export":
            p.add_argument("--scope", choices=["broad", "c11", "union", "all"], default="union")
            p.add_argument("--seed", type=int, default=10321)
            p.add_argument("--selection")
            p.add_argument("--index-only", action="store_true", help="Small metadata frame; hydrate only selected human items")
            p.add_argument("--out", required=True)
    p = sub.add_parser("configure")
    p.add_argument("--catalog", default="configs/provider_catalog.yaml")
    p.add_argument("--models", nargs="+", default=["claude_opus5", "gpt6_astra", "gpt6_luna_judge"])
    p.add_argument("--effort", default="high")
    p.add_argument("--output-tokens", type=int, default=32768)
    p.add_argument("--luna-source", help="Copy the accepted Luna profile from this frozen source segment")
    p.add_argument("--out", required=True)
    p = sub.add_parser("run")
    p.add_argument("--items", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--judge", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--subset", nargs="+", help="Select any listed subset tag, e.g. broad c11 human_core")
    p.add_argument("--concurrency", type=int, default=3)
    p.add_argument("--max-items", type=int)
    p.add_argument("--replicate", type=int, default=1)
    p.add_argument("--retry-failed", action="store_true")
    p.add_argument("--reset-failed", action="store_true",
                   help="Once per failed item, grant three fresh attempts in the existing output. Preserve past attempt/cost records; do not reset valid or uncertain judgements.")
    p.add_argument("--retry-uncertain", action="store_true")
    p = sub.add_parser("estimate")
    p.add_argument("--items", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--judge", required=True)
    p.add_argument("--subset", nargs="+")
    p.add_argument("--expected-output-tokens", type=int, default=3000)
    p = sub.add_parser("merge")
    p.add_argument("--items", nargs="+", required=True)
    p.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.command in {"inventory", "export"}:
        paths = _segments(args.study, args.runs_root, args.source)
        if args.command == "inventory":
            result = inventory(paths, args.models, set(args.exclude))
        else:
            result = export_items(paths, args.out, scope=args.scope, seed=args.seed, models=args.models,
                                  excluded=set(args.exclude), selection_file=args.selection, index_only=args.index_only)
    elif args.command == "configure":
        result = configure(args.catalog, args.models, args.out, args.effort, args.output_tokens, args.luna_source)
    elif args.command == "estimate":
        result = estimate(args.items, args.config, args.judge, args.subset, args.expected_output_tokens)
    elif args.command == "merge":
        result = merge_items(args.items, args.out)
    else:
        result = run_judge(args.items, args.config, args.judge, args.out, concurrency=args.concurrency,
            max_items=args.max_items, subset=args.subset, retry_failed=args.retry_failed,
            retry_uncertain=args.retry_uncertain, replicate=args.replicate, reset_failed=args.reset_failed)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
