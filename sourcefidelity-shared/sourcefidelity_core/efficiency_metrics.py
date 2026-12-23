"""R198/R199 matched benchmark comparison and bounded-path adoption bar."""
from __future__ import annotations

VERSION = "efficiency-metrics-v1"


def compute_cost(prompt_tokens, completion_tokens, cached_tokens=0,
                 input_price_per_million=0.0, output_price_per_million=0.0):
    """Cost from token counts and identical per-million prices."""
    cached = min(int(cached_tokens or 0), int(prompt_tokens or 0))
    billed_input = max(0, int(prompt_tokens or 0) - cached)
    cached_price = input_price_per_million * 0.1
    return round((billed_input * input_price_per_million
                  + cached * cached_price
                  + int(completion_tokens or 0) * output_price_per_million) / 1_000_000, 6)


def matched_benchmark(app, skill_direct, skill_bounded):
    """Compare three runs only when paper, model, pricing and cache state match."""
    rows = {"app": app or {}, "skill_direct": skill_direct or {},
            "skill_bounded": skill_bounded or {}}
    keys = ("paper_id", "model", "pricing", "cache_state")
    mismatches = []
    for key in keys:
        values = [row.get(key) for row in rows.values()]
        if any(value != values[0] for value in values[1:]):
            mismatches.append({"field": key, "values": values})
    result = {"schema": VERSION, "valid": not mismatches,
              "mismatches": mismatches, "rows": {}}
    for name, row in rows.items():
        result["rows"][name] = {
            "prompt_tokens": row.get("prompt_tokens", 0),
            "completion_tokens": row.get("completion_tokens", 0),
            "cached_tokens": row.get("cached_tokens", 0),
            "cost_usd": row.get("cost_usd"),
            "wall_seconds": row.get("wall_seconds"),
            "max_request_tokens": row.get("max_request_tokens"),
            "model_calls": row.get("model_calls"),
            "tool_seconds": row.get("tool_seconds"),
            "stage_breakdown": row.get("stage_breakdown") or {},
        }
    return result


def adoption_bar(metrics):
    """R199 R60 bar: default only when every condition holds; else opt-in."""
    metrics = metrics or {}
    failed = []
    gold = int(metrics.get("gold_verdicts") or 0)
    if gold < 18:
        failed.append(f"gold verdicts {gold} < 18/20")
    if not metrics.get("bibliography_complete"):
        failed.append("bibliography/hyperlink completeness not demonstrated")
    wall = float(metrics.get("wall_minutes") or 999)
    if wall > 16:
        failed.append(f"wall {wall} min > 16")
    cost = float(metrics.get("cost_usd") if metrics.get("cost_usd") is not None else 999)
    if cost > 0.10:
        failed.append(f"cost ${cost:.3f} > $0.10")
    if int(metrics.get("max_request_tokens") or 10**9) > 100_000:
        failed.append("max request exceeds 100k tokens")
    if metrics.get("main_context_full_source"):
        failed.append("full source read in main context")
    if int(metrics.get("stable_runs") or 0) < 2:
        failed.append("fewer than two stable runs")
    if int(metrics.get("verdict_differences") or 0) > 1:
        failed.append("runs differ by more than one verdict")
    return {"schema": VERSION, "eligible": not failed,
            "mode": "default" if not failed else "opt_in", "failed": failed}


def quality_from_benchmark(result):
    """Translate `scripts/benchmark_review.py --json` output into R60 inputs."""
    result = result or {}
    verdicts = result.get("verdicts") or {}
    counts = result.get("counts") or {}
    complete = all(bool((counts.get(key) or {}).get("ok")) for key in ("A", "B", "HL"))
    return {"gold_verdicts": int(verdicts.get("agree") or 0),
            "gold_total": int(verdicts.get("total") or 0),
            "bibliography_complete": complete,
            "counts": {key: counts.get(key) for key in ("A", "B", "HL")},
            "ok": bool(result.get("ok"))}


def verdict_stability(left, right):
    """R205: compare two findings files; within one differing verdict is stable."""
    def by_id(findings):
        return {item.get("id"): item.get("judgment")
                for item in (findings or {}).get("occurrences", []) or []
                if isinstance(item, dict) and item.get("id")}
    a, b = by_id(left), by_id(right)
    ids = sorted(set(a) | set(b))
    differences = [{"id": oid, "left": a.get(oid), "right": b.get(oid)}
                   for oid in ids if a.get(oid) != b.get(oid)]
    return {"schema": VERSION, "compared": len(ids),
            "differences": differences, "difference_count": len(differences),
            "stable": len(differences) <= 1}
