from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import time
from datetime import date

from .config import resolve_endpoint
from .credentials import CredentialError, validate_credentials
from .costs import cost_from_usage, conservative_request_reservation, estimate_request_cost
from .dataset import Dataset
from .prompts import build_generation_request
from .providers import BatchHandle, GenerationRequest, GenerationResponse, ProviderError, TokenUsage, build_provider
from .store import Store
from .util import canonical, digest, estimated_tokens, project_root, read_jsonl, token_upper_bound, write_json


def load_run(root: str | Path, *, read_only_generation_source: bool = False):
    root = Path(root).resolve()
    cfg = json.loads((root / "config.frozen.json").read_text(encoding="utf-8"))
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if digest(cfg) != manifest["config_sha256"]:
        raise ValueError("Frozen configuration was edited. Create a new run for protocol changes.")
    # Code revisions are provenance, not a resume gate. Keep the actual
    # experimental inputs and existing request identities unchanged.
    path = Path(cfg["dataset"])
    if not path.exists():
        path = project_root() / "data/heerbench_v1"
    dataset = Dataset(path)
    dataset.validate()
    if dataset.fingerprint != cfg["dataset_fingerprint"]:
        raise ValueError("Run dataset differs from the planned dataset")
    plan = read_jsonl(root / "plan.jsonl")
    if digest(plan) != manifest["plan_sha256"]:
        raise ValueError("Frozen request plan was edited")
    return root, cfg, dataset, plan


def context_check(request: GenerationRequest, model: dict) -> dict:
    text = request.system + "\n" + request.prefix + "\n" + request.task
    method = "utf8_bytes_divided_by_3_plus_25_percent_margin_and_1024_framing_tokens"
    estimate = int(estimated_tokens(text) * 1.25) + 1024
    if model.get("tokenizer_file"):
        from tokenizers import Tokenizer
        import hashlib
        path = Path(model["tokenizer_file"])
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        if sha != model.get("tokenizer_sha256"):
            raise ValueError("Tokenizer asset changed or has no frozen sha256")
        estimate = len(Tokenizer.from_file(str(path)).encode(text, add_special_tokens=False).ids) + 1024
        method = "local_tokenizer_plus_1024_message_framing_tokens"
    bound = token_upper_bound(text) + 1024
    limit = model.get("max_context_tokens")
    input_limit = model.get("max_input_tokens", limit)
    if not limit or not input_limit:
        return {"fits_estimate": False, "reason": "Unverified context capacity", "method": method,
                "input_estimate": estimate, "byte_upper_bound": bound}
    return {"fits_estimate": estimate <= input_limit and estimate + request.max_output_tokens <= limit,
            "fits_byte_bound": bound <= input_limit and bound + request.max_output_tokens <= limit,
            "input_estimate": estimate, "byte_upper_bound": bound, "method": method,
            "max_context_tokens": limit, "max_input_tokens": input_limit,
            "output_reservation": request.max_output_tokens,
            "note": "The exact complete prompt is sent. Provider context errors remain visible; no truncation."}


def effective_transport(cfg: dict, model: dict) -> str:
    requested = cfg["execution"]["transport"]
    # Google batch quotas and queue delays: use standard HTTP for new Gemini
    # calls, including pending requests in older plans. Existing batches are
    # still collected by _collect, with their original transport and pricing.
    native = model.get("kind") in {"openai_responses", "anthropic"}
    return "batch" if requested == "batch" and native else "standard"


def price_is_current(model: dict) -> bool:
    expiry = model.get("pricing_valid_until")
    return not expiry or date.today().isoformat() <= str(expiry)


def selected_record(record, model_ids=None, repetitions=None):
    row = record.get("plan", record)
    return ((model_ids is None or row["model_id"] in model_ids) and
            (repetitions is None or row["repetition"] in repetitions.get(row["model_id"], [])))


def preflight(root: str | Path, check_credentials: bool = False, model_ids=None) -> dict:
    root, cfg, dataset, plan = load_run(root)
    reports = []
    for model in cfg["models"]:
        if model_ids is not None and model["id"] not in model_ids:
            continue
        problems, warnings = [], []
        if model.get("enabled") is False:
            problems.append(model.get("provision_note", "Model is not enabled"))
        if model.get("provider_max_output_tokens") and model["max_output_tokens"] > model["provider_max_output_tokens"]:
            problems.append("Configured output budget exceeds the verified provider output ceiling")
        try:
            resolved = resolve_endpoint(model)
        except ValueError as exc:
            resolved = model
            problems.append(str(exc))
        if check_credentials and not cfg["is_mock"]:
            try:
                validate_credentials(resolved)
            except CredentialError as exc:
                problems.append(str(exc))
        if not price_is_current(model):
            warnings.append("The saved rate card has expired. Cost estimates are unavailable until prices are refreshed.")
            if cfg["execution"].get("max_cost_usd") is not None:
                problems.append("An expired price card cannot enforce a cost cap")
        contexts = []
        seen = set()
        for row in plan:
            unit = (row["question_id"], row["condition"])
            if row["model_id"] != model["id"] or unit in seen:
                continue
            seen.add(unit)
            # Reserve actual oracle answers for preflight. Actual sequential outputs checked again before every call.
            parents = {p: dataset.by_id[p]["expected_answer"] for p in row["parent_question_ids"]}
            req = build_generation_request(row, cfg, dataset, parents)
            check = context_check(req, model)
            contexts.append(check)
            if not check["fits_estimate"]:
                problems.append(f"Estimated full prompt exceeds verified capacity: {row['question_id']} {row['condition']}")
        if any(not c.get("fits_byte_bound") for c in contexts):
            warnings.append("Some prompts fit only an estimate. Use a frozen local tokenizer for tighter admission checks.")
        if effective_transport(cfg, model) == "standard" and cfg["execution"]["transport"] == "batch":
            warnings.append("This endpoint uses standard requests and standard pricing; batch dispatch is not used.")
        if model.get("weight_revision") in {None, "unknown", "provider_managed", "provider_managed_preview"}:
            warnings.append("Weight revision is not independently pinned; retain returned identities and run dates.")
        reports.append({"model_id": model["id"], "ready": not problems,
                        "problems": sorted(set(problems)), "warnings": warnings,
                        "effective_transport": effective_transport(cfg, model),
                        "max_input_estimate": max((c["input_estimate"] for c in contexts), default=0),
                        "max_byte_upper_bound": max((c["byte_upper_bound"] for c in contexts), default=0)})
    result = {"ready": all(m["ready"] for m in reports), "models": reports,
              "network_requests": 0, "credentials_checked": check_credentials}
    write_json(root / "preflight.json", result)
    return result


def estimate_run(root: str | Path, expected_output_tokens: int = 1000) -> dict:
    from .cost_estimation import estimate_generation_request_cost

    if type(expected_output_tokens) is not int or expected_output_tokens < 1:
        raise ValueError("Expected output tokens must be a positive integer")
    root, cfg, dataset, plan = load_run(root)
    reports = []
    for model in cfg["models"]:
        total, upper = Decimal(0), Decimal(0)
        complete, upper_complete = price_is_current(model), price_is_current(model)
        reps = defaultdict(Decimal)
        n = 0
        for row in plan:
            if row["model_id"] != model["id"]:
                continue
            parents = {p: dataset.by_id[p]["expected_answer"] for p in row["parent_question_ids"]}
            req = build_generation_request(row, cfg, dataset, parents)
            estimate = estimated_tokens(req.system + req.prefix + req.task) + 256
            # Prior generated answers do not yet exist. Reserve output caps for every direct parent.
            bound = token_upper_bound(req.system + req.prefix + req.task) + 1024
            if row["condition"] == "E3":
                bound += len(row["parent_question_ids"]) * model["max_output_tokens"] * 4
            mode = effective_transport(cfg, model)
            cost = estimate_generation_request_cost(req, model, mode, estimate, expected_output_tokens)
            reserve = conservative_request_reservation(bound, req.max_output_tokens,
                                                       model.get("pricing", {}), mode)
            n += 1
            if cost.complete:
                total += Decimal(cost.total_usd)
                reps[row["repetition"]] += Decimal(cost.total_usd)
            else:
                complete = False
            if reserve.complete:
                upper += Decimal(reserve.total_usd)
            else:
                upper_complete = False
        reports.append({"model_id": model["id"], "requests": n, "transport": effective_transport(cfg, model),
                        "generation_estimate_usd": str(total) if complete else None,
                        "generation_estimate_per_repetition_usd": {str(k): str(v) for k, v in reps.items()} if complete else None,
                        "conservative_reservation_usd": str(upper) if upper_complete else None,
                        "pricing_complete": complete})
    result = {"models": reports, "expected_output_tokens_per_answer": expected_output_tokens,
              "assumptions": ["Estimated input tokens, no cache hits. New Google/Gemini calls use standard pricing; OpenAI and Anthropic can use batch pricing.",
                              "Every configured cache breakpoint is assumed to miss and write its prefix at the stated TTL rate.",
                              "References substitute for unknown generated parents in the planning estimate.",
                              "Output includes billed reasoning where the provider reports it.",
                              "Judge costs have a separate offline forecast and are recalculated from observed usage after scoring.",
                              "Pilot measurements supersede these estimates. Tax, hosting, storage and failed-attempt charges may be additional."],
              "generation_total_usd": str(sum(Decimal(x["generation_estimate_usd"]) for x in reports))
                  if all(x["pricing_complete"] for x in reports) else None}
    write_json(root / "cost_estimate.json", result)
    return result


class Runner:
    def __init__(self, root: str | Path, *, provider_factory=build_provider):
        self.root, self.cfg, self.dataset, self.plan = load_run(root)
        self.store = Store(self.root)
        for row in self.plan:
            self.store.add(row)
        self.factory = provider_factory
        self.providers = {}

    def close(self):
        for p in self.providers.values():
            p.close()
        self.store.close()

    def model(self, row: dict) -> dict:
        models = self.cfg["models"] if not row.get("judge_role") else self.cfg["judge_models"]
        key = row.get("executor_id", row["model_id"])
        return next(m for m in models if m["id"] == key)

    def provider(self, row: dict):
        model = self.model(row)
        key = model["id"]
        if key not in self.providers:
            resolved = resolve_endpoint(model)
            # Endpoint locations are not secrets. Freeze them at first execution.
            path = self.root / "resolved_endpoints.json"
            endpoints = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            location = resolved.get("base_url")
            if key in endpoints and endpoints[key] != location:
                raise ValueError("Endpoint changed within a frozen run. Create a new run.")
            endpoints[key] = location
            write_json(path, endpoints)
            self.providers[key] = self.factory(resolved)
        return self.providers[key]

    def request(self, record: dict) -> GenerationRequest:
        if record["request"]:
            return GenerationRequest(**self.store.unpack_request(record["request"]))
        row = record["plan"]
        answers = {}
        for pid, qid in zip(row["parent_request_ids"], row["parent_question_ids"]):
            parent = self.store.get(pid)
            if parent["state"] != "succeeded":
                raise ValueError("Parent request has not succeeded")
            answers[qid] = parent["result"]["text"]
        return build_generation_request(row, self.cfg, self.dataset, answers)

    def ready(self, kind: str, model_ids=None, repetitions=None) -> list[dict]:
        result = []
        for r in self.store.rows(kind):
            if not selected_record(r, model_ids, repetitions):
                continue
            if r["state"] != "pending":
                continue
            parents = [self.store.get(p) for p in r["plan"].get("parent_request_ids", [])]
            if any(p is None for p in parents):
                raise ValueError("Unknown parent request in frozen plan")
            if any(p["state"] in {"failed", "blocked", "unscorable"} for p in parents):
                self.store.update(r["id"], "blocked", error={"kind": "upstream_transport_failure"})
            elif all(p["state"] == "succeeded" for p in parents):
                result.append(r)
        return result

    def _reservation(self, record: dict, request: GenerationRequest, mode: str):
        model = self.model(record["plan"])
        check = context_check(request, model)
        if not check["fits_estimate"]:
            raise ValueError("Complete prompt does not fit configured model context: " + request.request_id)
        reserve = conservative_request_reservation(check["byte_upper_bound"], request.max_output_tokens,
                                                    model.get("pricing", {}), mode).to_dict()
        if not price_is_current(model):
            reserve.update(complete=False, total_usd=None, note="Saved rate card expired")
        return check, reserve

    def _check_budget(self, reserves: list[dict]):
        cap = self.cfg["execution"].get("max_cost_usd")
        if cap is not None:
            if not all(r["complete"] for r in reserves):
                raise ValueError("Cannot enforce a cost cap with missing token prices")
            committed = Decimal(0)
            for e in self.store.db.execute("SELECT detail FROM events WHERE event='cost_reserved'"):
                value = json.loads(e[0])
                if value["complete"]:
                    committed += Decimal(value["total_usd"])
            if committed + sum(Decimal(r["total_usd"]) for r in reserves) > Decimal(str(cap)):
                raise ValueError("Conservative cumulative reservation reaches max_cost_usd. The journal is safe to resume.")

    def _reserve(self, record: dict, request: GenerationRequest, mode: str):
        check, reserve = self._reservation(record, request, mode)
        self._check_budget([reserve])
        self.store.event(record["id"], "context_check", check)
        self.store.event(record["id"], "cost_reserved", reserve)

    def _finish(self, record: dict, response: GenerationResponse):
        result = response.to_dict()
        result["output_flags"] = {
            "empty_answer": not bool(response.text.strip()),
            "output_limit_reached": response.finish_reason in {"length", "max_tokens", "MAX_TOKENS", "incomplete"},
            "refusal_or_safety_stop": response.finish_reason in {"content_filter", "SAFETY", "refusal"},
            "note": "These flags do not trigger semantic retries. Judge protocol validation is separate."}
        model = self.model(record["plan"])
        result["cost"] = cost_from_usage(response.usage, model.get("pricing", {}), response.execution_mode).to_dict()
        if not price_is_current(model):
            result["cost"].update(complete=False, total_usd=None,
                                  note="Saved rate card expired before this response; reconcile against the provider invoice")
        state = "succeeded"
        if record["kind"] == "judge":
            from .judge import (JudgeRequest, validate_judgement, score_judgement,
                                JudgeValidationError, MAX_JUDGE_ATTEMPTS)
            current = self.store.get(record["id"])
            history = list((current["result"] or {}).get("judge_attempt_history", []))
            contract = JudgeRequest(**json.loads(self.store.get_blob(record["plan"]["judge_contract_blob"])))
            try:
                judgement = validate_judgement(response.text, contract)
                result["judgement"] = judgement
                result["score"] = score_judgement(judgement, contract)
                if not result["score"]["scoreable"]:
                    state = "unscorable"
            except JudgeValidationError as exc:
                # Retry only malformed protocol responses, never a valid adverse or
                # unscorable verdict. Identical frozen request, first valid response.
                error = {"kind": "judge_protocol_error", "message": str(exc)}
                history.append({"attempt": current["attempts"], "status": "invalid",
                                "error": error, "response": result.copy()})
                result["judge_attempt_history"] = history
                state = "pending" if current["attempts"] < MAX_JUDGE_ATTEMPTS else "failed"
                # Store raw output and next state atomically in the same journal row.
                self.store.update(record["id"], state, result=result, error=error)
                return
            history.append({"attempt": current["attempts"], "status": state,
                            "error": None, "response": result.copy()})
            result["judge_attempt_history"] = history
        self.store.update(record["id"], state, result=result)

    def _failure(self, record: dict, exc: ProviderError):
        current = self.store.get(record["id"])
        state = "uncertain" if exc.submission_uncertain else "failed"
        limit = self.cfg["execution"]["max_attempts"]
        if record["kind"] == "judge":
            from .judge import MAX_JUDGE_ATTEMPTS
            limit = min(limit, MAX_JUDGE_ATTEMPTS)
        if exc.retryable and not exc.submission_uncertain and current["attempts"] < limit:
            state = "pending"
        self.store.update(record["id"], state, error=exc.to_dict())
        return state

    def _progress(self, kind: str, phase: str, record=None, *, model_ids=None, repetitions=None):
        """Emit bounded metadata to stderr without changing machine-readable stdout.

        Request bodies, generated text and credentials are deliberately excluded.
        HEERBENCH_PROGRESS=0 silences the display for scripted consumers.
        """
        if os.environ.get("HEERBENCH_PROGRESS", "1").lower() in {"0", "false", "no"}:
            return
        # Read only state/plan metadata, never all generated answers on each update.
        if model_ids is None and repetitions is None:
            counts = Counter({r["state"]: r["n"] for r in self.store.db.execute(
                "SELECT state, COUNT(*) AS n FROM tasks WHERE kind=? GROUP BY state", (kind,))})
        else:
            rows = self.store.db.execute("SELECT state, plan FROM tasks WHERE kind=?", (kind,))
            counts = Counter(r["state"] for r in rows
                             if selected_record(json.loads(r["plan"]), model_ids, repetitions))
        complete = sum(counts[state] for state in ("succeeded", "failed", "blocked", "unscorable"))
        detail = ""
        if record is not None:
            plan = record["plan"]
            executor = plan.get("executor_id", plan["model_id"])
            detail = f" | {executor} {plan['condition']} {plan['question_id']}"
        states = " ".join(f"{name}={counts[name]}" for name in
                          ("succeeded", "failed", "blocked", "unscorable", "uncertain", "submitted", "running") if counts[name])
        print(f"[HEERBench] {kind} {complete}/{sum(counts.values())} complete | {phase}{detail}"
              + (f" | {states}" if states else ""), file=sys.stderr, flush=True)

    def step(self, kind: str = "generation", max_requests: int | None = None, *, model_ids=None,
             repetitions=None, concurrency: int = 1, transport: str | None = None,
             cancel_batches: bool = False) -> dict:
        """Resume once: collect completed batches, then dispatch dependency-ready work.

        Native batches return immediately. Invoke again after completion for the next wave.
        Standard requests run to the requested limit or completion. No hidden background process.
        """
        if type(concurrency) is not int or concurrency < 1:
            raise ValueError("concurrency must be a positive integer")
        if transport not in {None, "standard"} or (kind != "judge" and (transport or cancel_batches)):
            raise ValueError("Transport override and batch cancellation are supported only for judging")
        def mode_for(record):
            return transport or effective_transport(self.cfg, self.model(record["plan"]))
        with self.store.lock():
            if kind == "generation" and self.cfg.get("reused_generation_only"):
                raise ValueError("This is a judge-development fork with fixed target responses. Target generation is disabled.")
            if not self.cfg["is_mock"] and kind == "generation":
                check = preflight(self.root, check_credentials=True, model_ids=model_ids)
                if not check["ready"]:
                    raise ValueError("Preflight failed before any dispatch. Inspect preflight.json and create a corrected run.")
            if not self.cfg["is_mock"] and kind == "judge":
                active = {r["plan"]["executor_id"] for r in self.store.rows("judge")
                          if r["state"] in {"pending", "submitted", "running"} and selected_record(r, model_ids, repetitions)}
                for entry in self.cfg["judge_models"]:
                    if entry["id"] not in active:
                        continue
                    model = resolve_endpoint(entry)
                    if model.get("enabled") is False:
                        raise ValueError("A selected judge is disabled: " + model["id"])
                    validate_credentials(model)
                    if not price_is_current(model) and self.cfg["execution"].get("max_cost_usd") is not None:
                        raise ValueError("Expired judge rate card cannot enforce the cost cap")
            for record in self.store.rows(kind):
                if record["state"] == "running" and selected_record(record, model_ids, repetitions):
                    self.store.update(record["id"], "uncertain", error={"kind": "interrupted_request",
                        "message": "Provider may have completed the call. Inspect logs before explicit recovery."})
            if concurrency > 1 and not self.cfg["is_mock"]:
                self.store.event(None, "standard_concurrency", {"kind": kind, "max_concurrent_requests": concurrency,
                                 "model_ids": sorted(model_ids) if model_ids is not None else None})
            self._progress(kind, "starting/resuming", model_ids=model_ids, repetitions=repetitions)
            if transport is not None or cancel_batches:
                self.store.event(None, "judge_transport_control", {"transport": transport,
                    "cancel_batches": cancel_batches,
                    "model_ids": sorted(model_ids) if model_ids is not None else None})
            self._collect(kind, model_ids, repetitions, cancel_batches=cancel_batches,
                          resume_cancelled=(kind == "judge" and (transport == "standard" or cancel_batches)))
            # Cancel mode is collect-only. Standard mode will not dispatch any
            # requests in a selected segment with unresolved earlier batch jobs.
            if cancel_batches or (transport == "standard" and self._unresolved_batches(kind, model_ids, repetitions)):
                self.store.export()
                self._progress(kind, "batch cancellation/collection only" if cancel_batches else
                               "waiting for unresolved batch jobs; no new requests dispatched",
                               model_ids=model_ids, repetitions=repetitions)
                return self.status()
            count = 0
            while max_requests is None or count < max_requests:
                ready = self.ready(kind, model_ids, repetitions)
                if not ready:
                    break
                remaining = (max_requests - count) if max_requests is not None else len(ready)
                record = ready[0]
                mode = mode_for(record)
                if self.cfg["is_mock"]:
                    for current in ready[:remaining]:
                        self._mock(current)
                        count += 1
                elif mode == "batch":
                    key = self.model(record["plan"])["id"]
                    same = [r for r in ready if self.model(r["plan"])["id"] == key][:remaining]
                    self._progress(kind, "submitting batch", record, model_ids=model_ids, repetitions=repetitions)
                    used = self._submit(same, kind)
                    count += used
                    self._progress(kind, "batch submission recorded", model_ids=model_ids, repetitions=repetitions)
                else:
                    standard = [r for r in ready if mode_for(r) == "standard"]
                    if concurrency > 1:
                        count += self._standard_parallel(standard[:remaining], kind, concurrency,
                                                         model_ids=model_ids, repetitions=repetitions)
                        continue
                    for record in standard[:remaining]:
                        req = self.request(record)
                        self._reserve(record, req, mode)
                        self.store.update(record["id"], "running", request=self.store.pack_request(req.to_dict()), attempt=True)
                        self._progress(kind, "request started", record, model_ids=model_ids, repetitions=repetitions)
                        try:
                            self._finish(record, self.provider(record["plan"]).generate(req))
                        except ProviderError as exc:
                            state = self._failure(record, exc)
                            self._progress(kind, f"request {state}", record, model_ids=model_ids, repetitions=repetitions)
                            if state == "pending":
                                time.sleep(min(60, max(exc.retry_after or 0, 2 ** self.store.get(record["id"])["attempts"])))
                        else:
                            current = self.store.get(record["id"])
                            phase = "request " + current["state"]
                            if kind == "judge" and current["state"] == "pending" and (current["error"] or {}).get("kind") == "judge_protocol_error":
                                from .judge import MAX_JUDGE_ATTEMPTS
                                phase = f"invalid response; retry queued ({current['attempts']}/{MAX_JUDGE_ATTEMPTS} attempts)"
                            self._progress(kind, phase, record, model_ids=model_ids, repetitions=repetitions)
                        count += 1
            self.ready(kind, model_ids, repetitions)  # propagate a final failed parent without generating a placeholder
            self.store.export()
            self._progress(kind, "step finished", model_ids=model_ids, repetitions=repetitions)
            return self.status()

    def _standard_parallel(self, records, kind, concurrency, *, model_ids=None, repetitions=None):
        """Only HTTP inference runs in workers. The orchestrator owns all journal,
        budget, request/dependency and result validation operations.

        The caller supplies a dependency-ready snapshot; children are admitted by
        ready() on the next pass, after their parents' results are committed.
        Ctrl+C stops admission and drains calls already dispatched.
        """
        from collections import deque
        from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
        import signal
        import threading

        queue = deque(records)
        active = {}
        count = 0
        pause_until = 0.0
        interrupted = False
        failure = None
        old_handler = None

        def stop(signum, frame):
            nonlocal interrupted
            interrupted = True

        if threading.current_thread() is threading.main_thread():
            old_handler = signal.signal(signal.SIGINT, stop)
        try:
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                while active or (queue and not interrupted and failure is None):
                    while (queue and len(active) < concurrency and not interrupted
                           and failure is None and time.monotonic() >= pause_until):
                        record = queue.popleft()
                        try:
                            req = self.request(record)
                            provider = self.provider(record["plan"])
                            self._reserve(record, req, "standard")
                            self.store.update(record["id"], "running",
                                              request=self.store.pack_request(req.to_dict()), attempt=True)
                            future = pool.submit(provider.generate, req)
                            active[future] = record
                            count += 1
                            self._progress(kind, "request started", record, model_ids=model_ids, repetitions=repetitions)
                        except Exception as exc:
                            # Drain already submitted requests before reporting an
                            # admission error (e.g. exhausted budget).
                            failure = exc
                    if not active:
                        if queue and not interrupted and failure is None:
                            time.sleep(min(1.0, max(0.0, pause_until - time.monotonic())))
                        continue
                    done, _ = wait(active, timeout=1.0, return_when=FIRST_COMPLETED)
                    for future in done:
                        record = active.pop(future)
                        try:
                            try:
                                response = future.result()
                            except ProviderError as exc:
                                state = self._failure(record, exc)
                                if state == "pending" or exc.http_status == 429:
                                    delay = max(exc.retry_after or 0, min(60, 2 ** self.store.get(record["id"])["attempts"]))
                                    pause_until = max(pause_until, time.monotonic() + delay)
                            else:
                                self._finish(record, response)
                                state = self.store.get(record["id"])["state"]
                            self._progress(kind, "request " + state, record, model_ids=model_ids, repetitions=repetitions)
                        except Exception as exc:
                            # Leave a call with an uncommitted result running;
                            # normal restart will mark it uncertain, never resend it.
                            if failure is None:
                                failure = exc
                # The next ready() pass may retry a request from this group.
                # Do not bypass the cooldown when the last active call fails.
                while not interrupted and failure is None and time.monotonic() < pause_until:
                    time.sleep(min(1.0, max(0.0, pause_until - time.monotonic())))
                if interrupted or failure is not None:
                    self.store.export()
                if failure is not None:
                    raise failure
                if interrupted:
                    raise KeyboardInterrupt
        finally:
            if old_handler is not None:
                signal.signal(signal.SIGINT, old_handler)
        return count

    def _mock(self, record):
        req = self.request(record)
        text = "OFFLINE PIPELINE CHECK. No language model answered this question."
        if record["kind"] == "judge":
            from .judge import JudgeRequest, mock_judgement
            contract = JudgeRequest(**json.loads(self.store.get_blob(record["plan"]["judge_contract_blob"])))
            text = canonical(mock_judgement(contract))
        self.store.update(record["id"], "running", request=self.store.pack_request(req.to_dict()), attempt=True)
        response = GenerationResponse(req.request_id, text, req.model, req.model, "mock", "mock",
                                      TokenUsage(input_tokens=0, output_tokens=0), {"is_mock": True},
                                      0.0, digest(req.to_dict()), "standard")
        self._finish(record, response)

    def _submit(self, records, kind):
        provider = self.provider(records[0]["plan"])
        chosen, requests = [], []
        for record in records[:self.cfg["execution"]["batch_max_requests"]]:
            req = self.request(record)
            if provider.estimate_batch_bytes(requests + [req]) > self.cfg["execution"]["batch_max_bytes"]:
                if not requests:
                    raise ValueError("One complete request exceeds configured batch payload size")
                break
            chosen.append(record)
            requests.append(req)
        local_id = "submission-" + digest([r.request_id for r in requests] + [self.store.get(r.request_id)["attempts"] for r in requests])[:24]
        reservations = [self._reservation(record, req, "batch") for record, req in zip(chosen, requests)]
        self._check_budget([r for _, r in reservations])
        # All requests are admitted before any reservation is committed.
        from .store import now
        events = []
        for record, (check, reserve) in zip(chosen, reservations):
            events += [(now(), record["id"], "context_check", canonical(check)),
                       (now(), record["id"], "cost_reserved", canonical(reserve))]
        with self.store.db:
            self.store.db.executemany("INSERT INTO events(time,task_id,event,detail) VALUES(?,?,?,?)", events)
        self.store.batch(local_id, self.model(chosen[0]["plan"])["id"], kind, "submitting",
                         [r.request_id for r in requests])
        for record, req in zip(chosen, requests):
            self.store.update(record["id"], "running", request=self.store.pack_request(req.to_dict()), attempt=True)
        try:
            handle = provider.submit_batch(requests, label=local_id)
            self.store.batch(local_id, self.model(chosen[0]["plan"])["id"], kind, "submitted", handle.request_ids, handle.to_dict())
            for record in chosen:
                self.store.update(record["id"], "submitted")
        except ProviderError as exc:
            self.store.batch(local_id, self.model(chosen[0]["plan"])["id"], kind,
                             "uncertain" if exc.submission_uncertain else "failed", [r.request_id for r in requests])
            for record in chosen:
                self._failure(record, exc)
        return len(chosen)

    def _unresolved_batches(self, kind, model_ids=None, repetitions=None):
        return any(b["state"] in {"submitted", "collecting", "submitting", "uncertain"}
                   and any(selected_record(self.store.get(i), model_ids, repetitions) for i in b["task_ids"])
                   for b in self.store.batches(kind))

    def _collect(self, kind, model_ids=None, repetitions=None, *, cancel_batches=False, resume_cancelled=False):
        if self.cfg["is_mock"]:
            return
        for batch in self.store.batches(kind):
            if batch["state"] not in {"submitted", "collecting"}:
                continue
            records = [self.store.get(i) for i in batch["task_ids"]]
            if not any(selected_record(r, model_ids, repetitions) for r in records):
                continue
            provider = self.provider(records[0]["plan"])
            handle = BatchHandle.from_dict(batch["handle"])
            status = provider.poll_batch(handle)
            self.store.event(None, "batch_poll", status.to_dict())
            if (cancel_batches and handle.provider == "openai_responses" and
                    not status.terminal and status.raw.get("status") == "in_progress"):
                # Do not cancel work belonging to models outside the requested scope.
                if not all(selected_record(r, model_ids, repetitions) for r in records):
                    raise ValueError("Selected models share an active judge batch with other models; cancel using the full study scope")
                self.store.event(None, "judge_batch_cancel_requested", {"batch_id": handle.batch_id,
                    "submission_id": batch["id"]})
                status = provider.cancel_batch(handle)
                self.store.event(None, "batch_poll", status.to_dict())
            if not status.terminal:
                continue
            self.store.batch(batch["id"], batch["model_id"], kind, "collecting", batch["task_ids"], handle.to_dict())
            output = provider.collect_batch(handle, {r["id"]: self.request(r) for r in records})
            for item in output:
                record = self.store.get(item["request_id"])
                # A pending retry means this batch response was already recorded.
                # Do not collect it twice after interruption during collection.
                if record["state"] in {"succeeded", "unscorable", "failed", "pending"}:
                    continue
                if item["status"] == "succeeded":
                    self._finish(record, item["response"])
                else:
                    error = item["error"] or {}
                    unfinished = (status.status == "cancelled" and
                                  (error.get("kind") == "missing_batch_result" or error.get("code") == "batch_cancelled"))
                    if (resume_cancelled and handle.provider == "openai_responses" and unfinished):
                        from .judge import MAX_JUDGE_ATTEMPTS
                        limit = min(self.cfg["execution"]["max_attempts"], MAX_JUDGE_ATTEMPTS)
                        # Count the original submission as an attempt, conservatively.
                        # The frozen request, previous invalid responses and events stay intact.
                        next_state = "pending" if record["attempts"] < limit else "failed"
                        detail = {"kind": "batch_unfinished", "provider_batch_id": handle.batch_id,
                                  "terminal_batch_status": status.status, "provider_error": error,
                                  "next_state": next_state, "attempt_limit": limit}
                        self.store.event(record["id"], "judge_batch_transport_recovery", detail)
                        self.store.update(record["id"], next_state, error=detail)
                    else:
                        self.store.update(record["id"], "failed", error=error)
            self.store.batch(batch["id"], batch["model_id"], kind, "collected", batch["task_ids"], handle.to_dict())

    def recover(self, ids: list[str], reason: str):
        if not reason.strip():
            raise ValueError("A recovery reason is required for the publication audit trail")
        with self.store.lock():
            for task_id in ids:
                row = self.store.get(task_id)
                if row and row["kind"] == "generation" and self.cfg.get("reused_generation_only"):
                    raise ValueError("A judge-development fork cannot regenerate its fixed target answers")
                if not row or row["state"] not in {"uncertain", "failed", "blocked"}:
                    raise ValueError("Only uncertain, failed or blocked requests can be explicitly recovered")
                if row["kind"] == "judge":
                    from .judge import MAX_JUDGE_ATTEMPTS
                    if row["attempts"] >= MAX_JUDGE_ATTEMPTS:
                        raise ValueError("Judge attempt limit reached. Preserve this failed judgement.")
                if row["result"] and (row["result"].get("text") or row["kind"] == "judge"):
                    raise ValueError("A returned answer cannot be regenerated selectively. Review the retained response.")
                self.store.event(task_id, "manual_recovery", {"reason": reason, "previous_error": row["error"],
                    "warning": "An uncertain prior attempt may have incurred charges."})
                self.store.update(task_id, "pending")

    def adopt_batch(self, submission_id: str, provider_batch_id: str, reason: str):
        """Attach a provider-confirmed job after an interrupted submission, without resending it."""
        if not reason.strip() or not provider_batch_id.strip():
            raise ValueError("A provider job ID and recovery reason are required")
        with self.store.lock():
            batches = self.store.batches("generation") + self.store.batches("judge")
            batch = next((b for b in batches if b["id"] == submission_id), None)
            if not batch or batch["state"] not in {"submitting", "uncertain"}:
                raise ValueError("No unresolved local submission with that ID")
            records = [self.store.get(i) for i in batch["task_ids"]]
            if any(r["result"] for r in records):
                raise ValueError("Cannot adopt a job over existing completed responses")
            provider = self.provider(records[0]["plan"])
            requests = [self.request(r) for r in records]
            custom, hashes = provider._batch_maps(requests)
            handle = BatchHandle(provider.kind, provider_batch_id, batch["task_ids"], custom, hashes)
            # This read verifies that the authenticated account can see the claimed job.
            provider.poll_batch(handle)
            self.store.event(None, "manual_batch_adoption", {"submission_id": submission_id,
                "provider_batch_id": provider_batch_id, "reason": reason,
                "note": "Result custom IDs and request payload hashes are checked again on collection."})
            self.store.batch(submission_id, batch["model_id"], batch["kind"], "submitted", batch["task_ids"], handle.to_dict())
            for record in records:
                self.store.update(record["id"], "submitted")

    def status(self):
        result = {kind: dict(Counter(r["state"] for r in self.store.rows(kind))) for kind in ("generation", "judge")}
        result["batches"] = [{"local_submission_id": b["id"], "state": b["state"],
                              "provider_batch_id": (b["handle"] or {}).get("batch_id")}
                             for kind in ("generation", "judge") for b in self.store.batches(kind)]
        return result
