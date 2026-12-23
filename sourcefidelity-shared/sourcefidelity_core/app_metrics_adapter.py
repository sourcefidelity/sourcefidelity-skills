"""R198 adapter from the application's single-run metrics to benchmark rows."""
from __future__ import annotations

VERSION = "app-metrics-adapter-v1"


def from_app_report(metrics, paper_id="", model="", pricing="", cache_state=""):
    """Map `report_run_metrics.single_run_metrics` output into a benchmark row.

    Missing fields remain missing (None) so a matched benchmark never treats
    unknown app usage as zero.
    """
    metrics = metrics or {}
    models = metrics.get("llm_by_model") or []
    prompt = sum(int(row.get("prompt_tokens") or 0) for row in models
                 if isinstance(row, dict))
    completion = sum(int(row.get("completion_tokens") or 0) for row in models
                     if isinstance(row, dict))
    cached = sum(int(row.get("prompt_cache_hit_tokens") or 0) for row in models
                 if isinstance(row, dict))
    calls = sum(int(row.get("calls") or 0) for row in models if isinstance(row, dict))
    stages = []
    for stage in metrics.get("processing_stages") or []:
        if not isinstance(stage, dict):
            continue
        stages.append({key: stage.get(key) for key in
                       ("stage", "wall_seconds", "llm_calls", "total_tokens",
                        "missing_usage_calls")})
    row = {"paper_id": paper_id, "model": model, "pricing": pricing,
           "cache_state": cache_state, "source": "app_single_run_metrics",
           "prompt_tokens": prompt if models else metrics.get("prompt_tokens"),
           "completion_tokens": completion if models else metrics.get("completion_tokens"),
           "cached_tokens": cached if models else metrics.get("cached_tokens"),
           "cost_usd": metrics.get("estimated_cost_usd"),
           "wall_seconds": metrics.get("wall_seconds"),
           "max_request_tokens": metrics.get("max_request_tokens"),
           "model_calls": calls if models else metrics.get("model_calls"),
           "tool_seconds": metrics.get("tool_seconds"),
           "stage_breakdown": stages}
    partial = bool(metrics.get("partial") or metrics.get("cost_estimate_partial")
                   or metrics.get("missing_usage_calls"))
    missing = [field for field in
               ("prompt_tokens", "completion_tokens", "cost_usd", "wall_seconds",
                "max_request_tokens", "model_calls", "tool_seconds")
               if row.get(field) is None]
    return {"schema": VERSION, "row": row, "partial": partial,
            "missing_fields": missing,
            "notes": ([f"app metrics do not expose {field}" for field in missing]
                      + (["app cost estimate is partial"] if partial else []))}
