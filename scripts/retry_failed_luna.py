"""Requeue terminally failed primary Luna tasks once, in their original study.

No inference here. Run finish_luna.ps1 -Step run after this script.
The native judge retains the first valid response and permits three fresh attempts.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path

from heerbench.store import Store, now
from heerbench.judge import MAX_JUDGE_ATTEMPTS

EXCLUDED = {"muse_spark13", "minimax_m3", "gemini31_pro"}
OPEN = {"pending", "running", "submitted", "uncertain"}
OPEN_BATCH = {"submitting", "submitted", "collecting", "uncertain"}
EVENT = "final_luna_technical_retry_reset"


def prepare(study: str, runs_root: Path) -> int:
    root = runs_root.resolve() / study
    folders = sorted(p.parent for p in (root / "segments").glob("*/manifest.json"))
    if not folders:
        raise ValueError(f"No study segments found: {root}")
    if MAX_JUDGE_ATTEMPTS != 3:
        raise ValueError("Expected native judge limit of three attempts; no changes made.")

    # Hold existing run locks while checking and updating the selected journals.
    # All checks precede writes so an unresolved batch cannot be reset accidentally.
    with ExitStack() as stack:
        work = []
        counts = Counter()
        for folder in folders:
            cfg = json.loads((folder / "config.frozen.json").read_text(encoding="utf-8-sig"))
            retained = {m["id"] for m in cfg["models"]} - EXCLUDED
            if not retained:
                continue
            if cfg.get("study_id") != study or cfg.get("is_mock"):
                raise ValueError(f"Not a production segment of {study}: {folder}")
            primary = cfg["judge"]["primary"]
            profile = next(m for m in cfg["judge_models"] if m["id"] == primary)
            if profile.get("model") != "gpt-6-luna" or profile.get("parameters", {}).get("reasoning", {}).get("effort") != "medium":
                raise ValueError(f"Unexpected primary judge in {folder}; no changes made.")
            if cfg["execution"]["max_attempts"] < 3:
                raise ValueError(f"Native execution permits fewer than three attempts: {folder}")
            if not (folder / "journal.sqlite").is_file():
                raise ValueError(f"Missing journal: {folder}")
            store = Store(folder)
            stack.callback(store.close)
            stack.enter_context(store.lock())
            if any(b["state"] in OPEN_BATCH for kind in ("generation", "judge") for b in store.batches(kind)):
                raise ValueError(f"Unresolved batches in {folder}. Complete -Step cancel first.")

            db = store.db
            generation = {r["id"]: r["state"] for r in db.execute(
                "SELECT id, state, plan FROM tasks WHERE kind='generation'")
                if json.loads(r["plan"])["model_id"] in retained}
            if any(state in OPEN for state in generation.values()):
                raise ValueError(f"Unfinished generations in {folder}.")
            if any(r[0] in OPEN for r in db.execute("SELECT state FROM tasks WHERE kind='judge'")):
                raise ValueError(f"Unfinished judging in {folder}. Finish/resume the current pass first.")
            already = {r[0] for r in db.execute("SELECT task_id FROM events WHERE event=?", (EVENT,))}
            candidates = []
            judged = Counter()
            for r in db.execute("SELECT id, state, plan FROM tasks WHERE kind='judge'"):
                p = json.loads(r["plan"])
                if (p.get("model_id") not in retained or p.get("judge_role") != "primary"
                        or p.get("executor_id") != primary):
                    continue
                gid = p["generation_request_id"]
                judged[gid] += 1
                if r["state"] != "failed":
                    counts[r["state"]] += 1
                    continue
                if r["id"] in already:
                    counts["failed_already_reset"] += 1
                    continue
                old = store.get(r["id"])
                result = old["result"] or {}
                if generation.get(gid) != "succeeded" or not old["request"]:
                    raise ValueError(f"Failed task lacks a successful answer or frozen judge request: {r['id']}")
                if "judgement" in result or "score" in result:
                    raise ValueError(f"Failed task unexpectedly contains a valid-looking judgement: {r['id']}")
                # Keep only compact technical/cost provenance, not the invalid response.
                history = result.get("judge_attempt_history")
                if history is None:
                    history = [{"response": result}] if result else []
                costs = [a.get("response", {}).get("cost") for a in history]
                detail = {
                    "reason": "User-reviewed terminal technical failures; one final recovery pass",
                    "previous_attempts": old["attempts"],
                    "previous_error_kind": (old["error"] or {}).get("kind"),
                    "previous_http_status": (old["error"] or {}).get("http_status"),
                    "previous_recorded_costs": [c for c in costs if c is not None],
                    "new_attempt_limit": 3,
                    "note": "One original judge task; previous invalid response discarded; prior attempts may have incurred charges."
                }
                candidates.append((r["id"], detail))
            if any(judged[gid] != 1 for gid, state in generation.items() if state == "succeeded"):
                raise ValueError(f"Missing or duplicate primary judge tasks in {folder}. Finish -Step prepare and run first.")
            work.append((store, candidates))
        if not work:
            raise ValueError("No retained production segments found.")
        total = 0
        for store, candidates in work:
            if not candidates:
                continue
            timestamp = now()
            with store.db:
                for task_id, detail in candidates:
                    changed = store.db.execute(
                        "UPDATE tasks SET state='pending', attempts=0, result=NULL, error=NULL, updated=? "
                        "WHERE id=? AND kind='judge' AND state='failed'", (timestamp, task_id))
                    if changed.rowcount != 1:
                        raise RuntimeError(f"Failed-task state changed: {task_id}")
                    store.db.execute("INSERT INTO events(time,task_id,event,detail) VALUES(?,?,?,?)",
                                     (timestamp, task_id, EVENT, json.dumps(detail, ensure_ascii=True)))
            # Refresh the existing exports; no second result set or journal is made.
            store.export()
            total += len(candidates)
            print(f"{store.root.name}: requeued {len(candidates)} failed primary judgements")
        print(f"Requeued failed Luna judgements: {total}")
        print(f"Successful unchanged: {counts['succeeded']}; unscorable unchanged: {counts['unscorable']}")
        print(f"Already reset and still failed (not reset again): {counts['failed_already_reset']}")
        print("No API requests sent. Continue with finish_luna.ps1 -Step run.")
        return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", default="conference_v103_r1")
    parser.add_argument("--runs-root", type=Path, default=Path("runs"))
    args = parser.parse_args()
    try:
        prepare(args.study, args.runs_root)
    except (ValueError, RuntimeError) as exc:
        parser.exit(1, f"HEERBench: {exc}\n")


if __name__ == "__main__":
    main()
