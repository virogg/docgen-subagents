"""Summarize measured runs and matched differences from a CSV."""

import argparse
import csv
import json
import math
import statistics
from dataclasses import dataclass
from pathlib import Path


METRICS = {
    "wall_seconds": ("Wall time (s)", ",.1f"),
    "peak_input_tokens": ("Peak input tokens per request", ",.0f"),
    "total_tokens": ("Total tokens, including cached input", ",.0f"),
    "uncached_input_tokens": ("Uncached input tokens", ",.0f"),
    "helper_seconds": ("Python helper time (s)", ",.3f"),
    "fidelity": ("MD-to-Code", ".4f"),
    "coverage": ("Code-to-MD", ".4f"),
    "f_quality": ("F-quality", ".4f"),
    "dus": ("DUS", ".4f"),
    "defects_found": ("Planted defects found per run", ".1f"),
    "positive_controls": ("Positive controls passed per run", ".1f"),
    "checklist_full": ("Checklist items fully met", ".0f"),
}


@dataclass(frozen=True)
class Run:
    block: str
    arm: str
    complete: bool
    metrics: dict[str, float]


def read_runs(lines):
    reader = csv.DictReader(lines)
    headers = reader.fieldnames or []
    if len(set(headers)) != len(headers) or not {"block", "arm", "complete"} <= set(headers):
        raise ValueError("CSV needs unique headers including block, arm, and complete")
    fields = [key for key in METRICS if key in headers]
    if not fields:
        raise ValueError("CSV has no recognized metric columns")

    runs = []
    observed = set()
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"line {reader.line_num}: wrong column count")
        block, arm, complete = (row[key].strip() for key in ("block", "arm", "complete"))
        if not block or not arm or complete not in {"true", "false"}:
            raise ValueError(f"line {reader.line_num}: block and arm are required, complete must be true or false")
        key = (block, arm)
        if key in observed:
            raise ValueError(f"line {reader.line_num}: duplicate block and arm {key}")
        observed.add(key)
        metrics = {}
        for field in fields:
            value = row[field].strip()
            if value:
                try:
                    number = float(value)
                except ValueError as error:
                    raise ValueError(f"line {reader.line_num}: invalid {field}: {value}") from error
                if not math.isfinite(number) or number < 0:
                    raise ValueError(f"line {reader.line_num}: {field} must be finite and nonnegative")
                metrics[field] = number
        runs.append(Run(block, arm, complete == "true", metrics))
    if not runs:
        raise ValueError("CSV must contain at least one run")
    return runs


def describe(values):
    """Describe available observations. A sample of one has no sample deviation."""
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "sample_stdev": statistics.stdev(values) if len(values) > 1 else None,
        "min": min(values),
        "max": max(values),
    }


def summarize(runs, baseline=None):
    """Calculate arm statistics and comparisons within matching experiment blocks."""
    grouped = {}
    for run in runs:
        grouped.setdefault(run.arm, []).append(run)
    if baseline is not None and baseline not in grouped:
        raise ValueError(f"unknown baseline arm: {baseline}")

    summary = {"baseline": baseline, "arms": {}, "paired_vs_baseline": {}}
    eligible = {}
    for arm, group in grouped.items():
        completed = {run.block: run.metrics for run in group if run.complete}
        eligible[arm] = completed
        metrics = {}
        for field in METRICS:
            values = [values[field] for values in completed.values() if field in values]
            if values:
                metrics[field] = describe(values)
        summary["arms"][arm] = {"completed": len(completed), "runs": len(group), "metrics": metrics}

    if baseline is not None:
        control = eligible[baseline]
        for arm, completed in eligible.items():
            if arm == baseline:
                continue
            comparisons = {}
            for field in METRICS:
                pairs = [(control[block][field], values[field]) for block, values in completed.items()
                         if field in values and block in control and field in control[block]]
                if pairs:
                    deltas = describe([right - left for left, right in pairs])
                    before = statistics.mean(left for left, _ in pairs)
                    comparisons[field] = {
                        "n": deltas["n"],
                        "mean_delta": deltas["mean"],
                        "median_delta": deltas["median"],
                        "sample_stdev_delta": deltas["sample_stdev"],
                        "relative_change_pct": 100 * deltas["mean"] / before if before else None,
                    }
            summary["paired_vs_baseline"][arm] = comparisons
    return summary


def render_table(summary):
    arms = summary["arms"]
    rows = [
        ["Metric", *arms],
        ["---", *(["---:"] * len(arms))],
        ["Completed runs", *(f"{group['completed']}/{group['runs']}" for group in arms.values())],
    ]
    for field, (label, style) in METRICS.items():
        samples = [group["metrics"].get(field) for group in arms.values()]
        if any(samples):
            rows.append([label, *(format(sample["mean"], style) if sample else "—" for sample in samples)])
    return "\n".join("| " + " | ".join(row) + " |" for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--baseline", help="control arm for paired statistics")
    parser.add_argument("--json", action="store_true", help="emit full statistics as JSON")
    args = parser.parse_args()
    try:
        with args.csv.open(newline="", encoding="utf-8") as file:
            summary = summarize(read_runs(file), baseline=args.baseline)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2, allow_nan=False) if args.json else render_table(summary))


if __name__ == "__main__":
    main()
