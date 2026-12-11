#!/usr/bin/env python3
"""Live & Mock-Verified Study Driver for SPHP-Delta (Delta-Aware KV-Cache Appending).

Runs paired or disjoint comparisons across:
  - baseline:     P2 Baseline (waits for RRF fusion F_{1:K})
  - commit:       SPHP-Commit (speculative full gen on H_{1:K}, keep or abort)
  - delta:        SPHP-Delta (speculative KV prefill on H_{1:K}, append F_{1:K} \\ H_{1:K})
  - delta_always: Optional SPHP-Delta with theta=0.0 (always append F_{1:K} \\ H_{1:K})

Supports:
  --part A       Quality & abstention study (K=5, top_k=10, limit=200, seed=42, temp=0.0)
  --part B       Context-scale & APC block-alignment staircase (K in {5, 10, 15, 20}, limit=60)
  --part C       Disjoint-query cold vs warm end-to-end latency study at K=20 (30 queries/arm x 2 repeats)
  --canary       5-query live canary check (K in {5, 15})
  --dry-run      Run against Node A MOCK_MODE=1 / local verification (0 GPU)
  --analyze      Re-aggregate an existing JSONL run file without querying servers
  --resume       Resume interrupted JSONL file by skipping completed (qid, k, arm, repeat_idx) tuples
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import http.client
import json
import math
from pathlib import Path
import random
import re
import string
import sys
import time
from typing import Any
import urllib.error
import urllib.request


DEFAULT_QUERIES = (
    r"C:\Users\Apath\.gemini\antigravity\brain\011dbe91-66a5-46c8-b6fe-e680eff2629e"
    r"\scratch\queries.dev.tsv"
)
DEFAULT_QRELS = (
    r"C:\Users\Apath\.gemini\antigravity\brain\011dbe91-66a5-46c8-b6fe-e680eff2629e"
    r"\scratch\qrels.dev.small.tsv"
)

STRICT_ABSTENTION_RE = re.compile(
    r"(?:^|\b)(?:"
    r"(?:the\s+)?provided\s+context\s+(?:does\s+not|do\s+not)"
    r"|there\s+is\s+no\s+(?:information|mention|explicit|clear|specific|evidence)"
    r"|(?:the\s+)?(?:text|context|passages?)\s+(?:does\s+not|do\s+not)\s+"
    r"(?:contain|state|provide|mention|explicitly|specify|include)"
    r"|not\s+(?:mentioned|stated|provided|specified)\s+in\s+(?:the\s+)?(?:provided\s+)?context"
    r"|cannot\s+(?:answer|determine)\s+(?:from|based\s+on)\s+(?:the\s+)?(?:provided\s+)?context"
    r")",
    re.I,
)


@dataclass(frozen=True)
class ArmSpec:
    arm: str
    sphp: bool
    sphp_mode: str
    overlap_threshold: float
    nonce_prefix: str


def build_arms(include_delta_always: bool = False) -> list[ArmSpec]:
    arms = [
        ArmSpec("baseline", sphp=False, sphp_mode="commit", overlap_threshold=0.5, nonce_prefix="p2"),
        ArmSpec("commit", sphp=True, sphp_mode="commit", overlap_threshold=0.5, nonce_prefix="cm"),
        ArmSpec("delta", sphp=True, sphp_mode="delta", overlap_threshold=0.5, nonce_prefix="dl"),
    ]
    if include_delta_always:
        arms.append(
            ArmSpec("delta_always", sphp=True, sphp_mode="delta", overlap_threshold=0.0, nonce_prefix="da")
        )
    return arms


def load_evaluable_sample(
    queries_path: Path,
    qrels_path: Path,
    limit: int,
    seed: int,
    offset: int = 0,
) -> tuple[list[tuple[str, str]], dict[str, set[str]]]:
    qrels: dict[str, set[str]] = {}
    with open(qrels_path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[0].strip():
                qrels.setdefault(parts[0].strip(), set()).add(parts[2].strip())

    queries: list[tuple[str, str]] = []
    with open(queries_path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
                qid = parts[0].strip()
                if qid in qrels:
                    queries.append((qid, parts[1].strip()))

    random.Random(seed).shuffle(queries)
    return queries[offset : offset + limit], qrels


def _normalize(text: str) -> str:
    text = text.lower().translate(str.maketrans("", "", string.punctuation))
    return " ".join(text.split())


def exact_match(a: str, b: str) -> float:
    na, nb = _normalize(a), _normalize(b)
    return float(na == nb and bool(na))


def token_f1(a: str, b: str) -> float:
    ta, tb = _normalize(a).split(), _normalize(b).split()
    if not ta or not tb:
        return 0.0
    ca: dict[str, int] = {}
    for w in ta:
        ca[w] = ca.get(w, 0) + 1
    cb: dict[str, int] = {}
    for w in tb:
        cb[w] = cb.get(w, 0) + 1
    common = sum(min(cnt, cb.get(w, 0)) for w, cnt in ca.items())
    if common == 0:
        return 0.0
    prec = common / len(tb)
    rec = common / len(ta)
    return 2.0 * prec * rec / (prec + rec)


def is_abstention(text: str) -> bool:
    return bool(STRICT_ABSTENTION_RE.search(text or ""))


def http_json(url: str, payload: dict[str, Any] | None = None, timeout: int = 180) -> dict[str, Any]:
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            if payload is None:
                req = urllib.request.Request(url, method="GET")
            else:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as exc:
            last_exc = exc
            if attempt == 0:
                print(f"[RETRY] Transient socket/HTTP error on {url}: {exc}; retrying once in 2s...", file=sys.stderr)
                time.sleep(2.0)
            else:
                raise RuntimeError(f"Request to {url} failed after 2 attempts: {exc}") from exc
    raise RuntimeError(f"Unreachable retry exit: {last_exc}")


def scrape_vllm_prefix_metrics(metrics_url: str | None) -> dict[str, Any] | None:
    """Read-only scrape of vLLM Prometheus /metrics for APC verification."""
    if not metrics_url:
        return None
    try:
        with urllib.request.urlopen(metrics_url, timeout=10) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        return {"error": str(exc)}

    out: dict[str, Any] = {}
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        if line.startswith("vllm:prefix_cache_queries_total"):
            out["prefix_cache_queries_total"] = float(line.rsplit(" ", 1)[-1])
        elif line.startswith("vllm:prefix_cache_hits_total"):
            out["prefix_cache_hits_total"] = float(line.rsplit(" ", 1)[-1])
        elif line.startswith("vllm:cache_config_info"):
            m_bs = re.search(r'block_size="([^"]+)"', line)
            m_epc = re.search(r'enable_prefix_caching="([^"]+)"', line)
            m_mc = re.search(r'mamba_cache_mode="([^"]+)"', line)
            out["block_size"] = m_bs.group(1) if m_bs else None
            out["enable_prefix_caching"] = m_epc.group(1) if m_epc else None
            out["mamba_cache_mode"] = m_mc.group(1) if m_mc else None
    return out


def mean_ci_95(values: list[float], n_boot: int = 2000, seed: int = 42) -> dict[str, float]:
    if not values:
        return {"n": 0, "mean": 0.0, "median": 0.0, "p95": 0.0, "ci95_lo": 0.0, "ci95_hi": 0.0}
    s = sorted(values)
    n = len(s)
    mean_v = sum(s) / n
    med_v = s[n // 2] if n % 2 == 1 else 0.5 * (s[n // 2 - 1] + s[n // 2])
    p95_idx = min(n - 1, int(math.ceil(0.95 * n)) - 1)
    p95_v = s[p95_idx]
    if n == 1:
        return {
            "n": 1,
            "mean": round(mean_v, 4),
            "median": round(med_v, 4),
            "p95": round(p95_v, 4),
            "ci95_lo": round(mean_v, 4),
            "ci95_hi": round(mean_v, 4),
        }
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        boots.append(sum(sample) / n)
    boots.sort()
    return {
        "n": n,
        "mean": round(mean_v, 4),
        "median": round(med_v, 4),
        "p95": round(p95_v, 4),
        "ci95_lo": round(boots[int(0.025 * n_boot)], 4),
        "ci95_hi": round(boots[min(n_boot - 1, int(0.975 * n_boot))], 4),
    }


def paired_wilcoxon(a_vals: list[float], b_vals: list[float]) -> float | None:
    if len(a_vals) < 10 or len(a_vals) != len(b_vals):
        return None
    diffs = [x - y for x, y in zip(a_vals, b_vals) if abs(x - y) > 1e-9]
    if len(diffs) < 10:
        return None
    try:
        from scipy.stats import wilcoxon
        res = wilcoxon(a_vals, b_vals)
        return round(float(res.pvalue), 6)
    except Exception:
        return None


def _summarize_slice(sub: list[dict[str, Any]], by_q: dict[str, dict[str, dict[str, Any]]], qrels: dict[str, set[str]], arm: str) -> dict[str, Any]:
    paired = [
        (r, by_q[str(r["qid"])]["baseline"])
        for r in sub
        if "baseline" in by_q.get(str(r["qid"]), {})
    ]
    f1s = [round(token_f1(r["answer_full"], b["answer_full"]), 4) for r, b in paired]
    ems = [exact_match(r["answer_full"], b["answer_full"]) for r, b in paired]
    abst_flags = [1.0 if is_abstention(r["answer_full"]) else 0.0 for r in sub]
    ttfts = [float(r["ttft_ms"]) for r in sub]
    gen_ttfts = [float(r.get("node_a_gen_ttft_ms", 0.0)) for r in sub]
    spec_ms = [float(r.get("spec_prefill_ms", 0.0)) for r in sub]
    dense_ms = [float(r.get("dense_ms", 0.0)) for r in sub]
    sparse_ms = [float(r.get("sparse_ms", 0.0)) for r in sub]
    ptoks = [float(r.get("prompt_tokens", 0)) for r in sub]
    ctoks = [float(r.get("cached_tokens", 0)) for r in sub]
    reuse_ratios = [
        (r["cached_tokens"] / r["spec_prompt_tokens"])
        for r in sub
        if r.get("spec_prompt_tokens", 0) > 0
    ]
    gold_in_ctx = []
    for r in sub:
        rel = qrels.get(str(r["qid"]), set())
        if rel:
            ctx_docs = set(r.get("delivered_doc_ids", []))
            gold_in_ctx.append(1.0 if (ctx_docs & rel) else 0.0)

    hits = [r for r in sub if r.get("sphp_hit") is True]
    misses = [r for r in sub if r.get("sphp_hit") is False]

    arm_block: dict[str, Any] = {
        "n": len(sub),
        "ttft_ms": mean_ci_95(ttfts),
        "node_a_gen_ttft_ms": mean_ci_95(gen_ttfts),
        "spec_prefill_ms": mean_ci_95(spec_ms),
        "sparse_ms": mean_ci_95(sparse_ms),
        "dense_ms": mean_ci_95(dense_ms),
        "prompt_tokens_mean": round(sum(ptoks) / max(1, len(ptoks)), 1),
        "cached_tokens_mean": round(sum(ctoks) / max(1, len(ctoks)), 1),
        "cache_reuse_ratio_on_prefill_mean": round(sum(reuse_ratios) / len(reuse_ratios), 4) if reuse_ratios else 0.0,
        "abstention_rate": round(sum(abst_flags) / max(1, len(abst_flags)), 4),
        "gold_passage_hit_rate": round(sum(gold_in_ctx) / len(gold_in_ctx), 4) if gold_in_ctx else None,
        "f1_vs_baseline": mean_ci_95(f1s),
        "em_vs_baseline": mean_ci_95(ems),
        "delta_docs_mean": round(sum(r.get("delta_docs_count", 0) for r in sub) / max(1, len(sub)), 3),
        "context_docs_mean": round(sum(r.get("context_docs_count", 0) for r in sub) / max(1, len(sub)), 3),
        "decode_tps_median": mean_ci_95([float(r.get("decode_tps", 0.0)) for r in sub])["median"],
    }

    if arm != "baseline" and len(paired) == len(sub) and len(paired) >= 10:
        paired_ttft_a = [float(r["ttft_ms"]) for r, _ in paired]
        paired_ttft_b = [float(b["ttft_ms"]) for _, b in paired]
        arm_block["wilcoxon_p_ttft_vs_baseline"] = paired_wilcoxon(paired_ttft_a, paired_ttft_b)

    if hits or misses:
        hit_paired = [(r, by_q[str(r["qid"])]["baseline"]) for r in hits if "baseline" in by_q.get(str(r["qid"]), {})]
        miss_paired = [(r, by_q[str(r["qid"])]["baseline"]) for r in misses if "baseline" in by_q.get(str(r["qid"]), {})]
        arm_block["hit_rate"] = round(len(hits) / max(1, len(hits) + len(misses)), 4)
        arm_block["hits"] = {
            "n": len(hits),
            "ttft_ms": mean_ci_95([float(r["ttft_ms"]) for r in hits]),
            "node_a_gen_ttft_ms": mean_ci_95([float(r.get("node_a_gen_ttft_ms", 0.0)) for r in hits]),
            "cached_tokens_mean": round(sum(r.get("cached_tokens", 0) for r in hits) / max(1, len(hits)), 1),
            "delta_docs_mean": round(sum(r.get("delta_docs_count", 0) for r in hits) / max(1, len(hits)), 3),
            "abstention_rate": round(sum(1.0 for r in hits if is_abstention(r["answer_full"])) / max(1, len(hits)), 4),
            "f1_vs_baseline": mean_ci_95([round(token_f1(r["answer_full"], b["answer_full"]), 4) for r, b in hit_paired]),
            "em_vs_baseline": mean_ci_95([exact_match(r["answer_full"], b["answer_full"]) for r, b in hit_paired]),
        }
        arm_block["misses"] = {
            "n": len(misses),
            "ttft_ms": mean_ci_95([float(r["ttft_ms"]) for r in misses]),
            "wasted_prefill_ms": mean_ci_95([float(r.get("wasted_prefill_ms") or 0.0) for r in misses]),
            "abstention_rate": round(sum(1.0 for r in misses if is_abstention(r["answer_full"])) / max(1, len(misses)), 4) if misses else 0.0,
            "f1_vs_baseline": mean_ci_95([round(token_f1(r["answer_full"], b["answer_full"]), 4) for r, b in miss_paired]),
        }
    return arm_block


def analyze_records(records: list[dict[str, Any]], qrels: dict[str, set[str]]) -> dict[str, Any]:
    """Compute paired quality, latency, cold/warm cache-state, abstention, recall, and APC KV cache reuse summaries."""
    by_k: dict[int, list[dict[str, Any]]] = {}
    for rec in records:
        by_k.setdefault(int(rec["context_k"]), []).append(rec)

    summary_by_k: dict[str, Any] = {}
    for k, k_recs in sorted(by_k.items()):
        by_q: dict[str, dict[str, dict[str, Any]]] = {}
        for r in k_recs:
            if int(r.get("repeat_idx", 0)) == 0:
                by_q.setdefault(str(r["qid"]), {})[r["arm"]] = r

        arms_present = sorted({r["arm"] for r in k_recs})
        repeats_present = sorted({int(r.get("repeat_idx", 0)) for r in k_recs})
        arm_reports: dict[str, Any] = {}

        for arm in arms_present:
            sub = [r for r in k_recs if r["arm"] == arm]
            arm_block = _summarize_slice(sub, by_q, qrels, arm)
            if len(repeats_present) > 1:
                cold_sub = [r for r in sub if int(r.get("repeat_idx", 0)) == 0]
                warm_sub = [r for r in sub if int(r.get("repeat_idx", 0)) >= 1]
                arm_block["cold"] = _summarize_slice(cold_sub, by_q, qrels, arm)
                arm_block["warm"] = _summarize_slice(warm_sub, by_q, qrels, arm)
            arm_reports[arm] = arm_block

        summary_by_k[str(k)] = arm_reports

    return {
        "title": "SPHP-Delta Study Report",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_records": len(records),
        "by_k": summary_by_k,
    }


def compute_delivered_doc_ids(res: dict[str, Any], arm: ArmSpec, context_k: int) -> list[str]:
    fused = list(res.get("fused_doc_ids") or [])[:context_k]
    if not arm.sphp:
        return fused
    sparse = list(res.get("sparse_doc_ids") or [])[:context_k]
    hit = res.get("sphp_hit")
    if hit is False:
        return fused
    if arm.sphp_mode == "commit":
        return sparse
    sparse_set = set(sparse)
    return sparse + [d for d in fused if d not in sparse_set]


def run_benchmark(args: argparse.Namespace) -> int:
    qrels_path = Path(args.qrels)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    arms = build_arms(include_delta_always=args.include_delta_always)

    if args.part == "A":
        k_schedule = [(5, 10)]
        default_limit = 200
        repeats = 1
        disjoint_arms = False
        offset = 0
    elif args.part == "B":
        k_schedule = [(5, 10), (10, 20), (15, 30), (20, 40)]
        default_limit = 60
        repeats = 1
        disjoint_arms = False
        offset = 0
    elif args.part == "C":
        k_schedule = [(20, 40)]
        default_limit = 30  # 30 unique fresh queries PER arm = 90 unique queries x 2 repeats = 180 calls
        repeats = 2
        disjoint_arms = True
        offset = 250
    elif args.part == "canary":
        k_schedule = [(5, 10), (15, 30)]
        default_limit = 5
        repeats = 1
        disjoint_arms = False
        offset = 0
    else:
        raise ValueError(f"Unsupported --part {args.part}")

    limit_per_arm = args.limit if args.limit is not None else default_limit
    if args.dry_run and args.limit is None:
        limit_per_arm = min(limit_per_arm, 4)

    total_needed = limit_per_arm * len(arms) if disjoint_arms else limit_per_arm
    sample, qrels = load_evaluable_sample(Path(args.queries), qrels_path, limit=total_needed, seed=args.seed, offset=offset)
    if len(sample) < total_needed:
        print(f"ERROR: needed {total_needed} queries from offset={offset}, found {len(sample)}", file=sys.stderr)
        return 1

    if args.analyze:
        records = [json.loads(ln) for ln in open(out_path, encoding="utf-8") if ln.strip()]
        rep = analyze_records(records, qrels)
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"Analyzed {len(records)} records -> {report_path}")
        return 0

    gw_health = http_json(args.gateway.rstrip("/") + "/health", timeout=10)
    print(f"Gateway health: {gw_health}")
    if args.node_a_health:
        na_health = http_json(args.node_a_health, timeout=10)
        print(f"Node A health: {na_health}")

    vllm_before = scrape_vllm_prefix_metrics(args.vllm_metrics_url)

    completed_keys: set[tuple[str, int, str, int]] = set()
    if args.resume and out_path.exists():
        with open(out_path, "r", encoding="utf-8") as f:
            for ln in f:
                if ln.strip():
                    rec = json.loads(ln)
                    completed_keys.add((str(rec["qid"]), int(rec["context_k"]), rec["arm"], int(rec.get("repeat_idx", 0))))
        print(f"Resuming: found {len(completed_keys)} existing records")

    run_tag = time.strftime("%Y%m%dT%H%M%S", time.gmtime())

    # Warmup one throwaway request on first sample query only if not already resuming with records
    if not args.skip_warmup and not completed_keys:
        warm_idx = 0 if not disjoint_arms else len(sample) - 1
        warm_q = sample[warm_idx][1]
        _ = http_json(
            args.gateway.rstrip("/") + "/query/benchmark",
            {
                "query": warm_q,
                "top_k": k_schedule[0][1],
                "mode": "hybrid",
                "rrf_k": args.rrf_k,
                "sphp": False,
                "context_k": k_schedule[0][0],
                "trial_nonce": f"warmup-{run_tag}",
                "temperature": args.temperature,
            },
        )
        print("Warmup request completed and discarded.")

    mode_open = "a" if (args.resume and out_path.exists()) else "w"
    if disjoint_arms:
        schedule_items = []
        for ctx_k, pool_k in k_schedule:
            for a_idx, arm in enumerate(arms):
                arm_slice = sample[a_idx * limit_per_arm : (a_idx + 1) * limit_per_arm]
                for q_idx, (qid, query_text) in enumerate(arm_slice, 1):
                    for rep_idx in range(repeats):
                        schedule_items.append((ctx_k, pool_k, q_idx, qid, query_text, arm, rep_idx))
    else:
        schedule_items = []
        for ctx_k, pool_k in k_schedule:
            for q_idx, (qid, query_text) in enumerate(sample, 1):
                for arm in arms:
                    for rep_idx in range(repeats):
                        schedule_items.append((ctx_k, pool_k, q_idx, qid, query_text, arm, rep_idx))

    total_trials = len(schedule_items)

    with open(out_path, mode_open, encoding="utf-8") as fout:
        for done_idx, (ctx_k, pool_k, q_idx, qid, query_text, arm, rep_idx) in enumerate(schedule_items, 1):
            key = (str(qid), ctx_k, arm.arm, rep_idx)
            if key in completed_keys:
                continue
            nonce = f"{run_tag}-{arm.nonce_prefix}-k{ctx_k}-r{rep_idx}-{q_idx:04d}"
            payload = {
                "query": query_text,
                "top_k": pool_k,
                "mode": "hybrid",
                "rrf_k": args.rrf_k,
                "sphp": arm.sphp,
                "sphp_mode": arm.sphp_mode,
                "overlap_threshold": arm.overlap_threshold,
                "context_k": ctx_k,
                "trial_nonce": nonce,
                "temperature": args.temperature,
            }
            res = http_json(args.gateway.rstrip("/") + "/query/benchmark", payload)
            ans_full = res.get("answer_full") or res.get("answer_preview") or ""
            timings = res.get("timings") or {}
            rec = {
                "part": args.part,
                "run_tag": run_tag,
                "qid": str(qid),
                "query": query_text,
                "context_k": ctx_k,
                "top_k": pool_k,
                "repeat_idx": rep_idx,
                "arm": arm.arm,
                "sphp": arm.sphp,
                "sphp_mode": arm.sphp_mode,
                "overlap_threshold": arm.overlap_threshold,
                "trial_nonce": nonce,
                "sphp_hit": res.get("sphp_hit"),
                "sphp_overlap": res.get("sphp_overlap"),
                "wasted_prefill_ms": res.get("wasted_prefill_ms"),
                "ttft_ms": timings.get("ttft_ms", 0.0),
                "decode_ms": timings.get("decode_ms", 0.0),
                "total_ms": timings.get("total_ms", 0.0),
                "sparse_ms": timings.get("sparse_ms", 0.0),
                "dense_ms": timings.get("dense_ms", 0.0),
                "fusion_ms": timings.get("fusion_ms", 0.0),
                "decode_tps": res.get("decode_tps", 0.0),
                "token_count": res.get("token_count", 0),
                "prompt_tokens": res.get("prompt_tokens", timings.get("prompt_tokens", 0)),
                "cached_tokens": res.get("cached_tokens", timings.get("cached_tokens", 0)),
                "spec_prompt_tokens": res.get("spec_prompt_tokens", timings.get("spec_prompt_tokens", 0)),
                "delta_docs_count": res.get("delta_docs_count", timings.get("delta_docs_count", 0)),
                "spec_prefill_ms": res.get("spec_prefill_ms", timings.get("spec_prefill_ms", 0.0)),
                "context_docs_count": res.get("context_docs_count", timings.get("context_docs_count", 0)),
                "node_a_gen_ttft_ms": res.get("node_a_gen_ttft_ms", timings.get("node_a_gen_ttft_ms", 0.0)),
                "fused_doc_ids": res.get("fused_doc_ids", []),
                "sparse_doc_ids": res.get("sparse_doc_ids", []),
                "dense_doc_ids": res.get("dense_doc_ids", []),
                "delivered_doc_ids": compute_delivered_doc_ids(res, arm, ctx_k),
                "answer_full": ans_full,
            }
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            print(
                f"[{done_idx:4d}/{total_trials}] k={ctx_k:2d} r={rep_idx} qid={qid} arm={arm.arm:<12} "
                f"hit={str(rec['sphp_hit']):<5} dense={rec['dense_ms']:.0f}ms ttft={rec['ttft_ms']:.1f}ms "
                f"ptok={rec['prompt_tokens']} ctok={rec['cached_tokens']} delta={rec['delta_docs_count']}"
            )

    vllm_after = scrape_vllm_prefix_metrics(args.vllm_metrics_url)
    records = [json.loads(ln) for ln in open(out_path, encoding="utf-8") if ln.strip()]
    rep = analyze_records(records, qrels)
    rep["provenance"] = {
        "part": args.part,
        "gateway": args.gateway,
        "node_a_health": args.node_a_health,
        "seed": args.seed,
        "limit_per_arm": limit_per_arm,
        "offset": offset,
        "repeats": repeats,
        "disjoint_arms": disjoint_arms,
        "temperature": args.temperature,
        "vllm_metrics_before": vllm_before,
        "vllm_metrics_after": vllm_after,
    }
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"\nCompleted {len(records)} records -> {out_path}")
    print(f"Summary report -> {report_path}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--part", choices=("A", "B", "C", "canary"), default="A")
    ap.add_argument("--gateway", default="http://127.0.0.1:8000")
    ap.add_argument("--node-a-health", default="http://10.8.0.1:8001/health")
    ap.add_argument("--vllm-metrics-url", default="")
    ap.add_argument("--queries", default=DEFAULT_QUERIES)
    ap.add_argument("--qrels", default=DEFAULT_QRELS)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--rrf-k", type=int, default=60)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--include-delta-always", action="store_true")
    ap.add_argument("--skip-warmup", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default="experiments/analysis/results/delta_kv_study_partA.jsonl")
    ap.add_argument("--report", default="experiments/analysis/results/delta_kv_study_partA_report.json")
    return ap.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(run_benchmark(parse_args()))
