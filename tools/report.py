#!/usr/bin/env python3
"""Report generator for VietEvalKit.

Reads:
- data/prompts_v1.jsonl
- data/model_outputs_v1.jsonl
- data/human_labels_v1.jsonl

Writes:
- report/results.md
- report/samples_before_after.md

Must not crash when labels are empty.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
import statistics
import sys
from typing import Any

# Allow `python tools/report.py` to work (ensure repo root on sys.path).
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.utils import (
    CRITERIA,
    check_constraints,
    format_constraints,
    read_jsonl,
    validate_gold_set,
    validate_human_labels,
    validate_model_outputs,
    validate_prompts,
    write_text_atomic,
)


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    # Minimal markdown table.
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def _histogram(counts: dict[int, int]) -> str:
    # Text histogram for scores 1..5.
    rows = []
    for s in range(1, 6):
        c = counts.get(s, 0)
        rows.append([str(s), str(c), "#" * min(c, 40)])
    return _md_table(["score", "count", "bar"], rows)


def _safe_mean(xs: list[float]) -> float | None:
    return statistics.mean(xs) if xs else None


def _safe_median(xs: list[float]) -> float | None:
    return statistics.median(xs) if xs else None


def _fmt_num(x: float | None) -> str:
    if x is None:
        return "n/a"
    return f"{x:.2f}"


def _snippet(text: str, *, max_lines: int = 4, max_chars: int = 420) -> str:
    lines = [ln.rstrip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln.strip()]
    s = "\n".join(lines[:max_lines]).strip()
    if len(s) > max_chars:
        s = s[: max_chars - 3].rstrip() + "..."
    return s


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate VietEvalKit markdown reports")
    ap.add_argument("--prompts", default="data/prompts_v1.jsonl")
    ap.add_argument("--outputs", default="data/model_outputs_v1.jsonl")
    ap.add_argument("--labels", default="data/human_labels_v1.jsonl")
    ap.add_argument("--gold", default="data/gold_set_v1.jsonl")
    ap.add_argument("--outdir", default="report")
    args = ap.parse_args(argv)

    prompts_raw = read_jsonl(args.prompts)
    outputs_raw = read_jsonl(args.outputs)
    labels_raw = read_jsonl(args.labels)
    gold_raw = read_jsonl(args.gold)

    prompts = validate_prompts(prompts_raw)
    outputs_by_id = validate_model_outputs(prompts, outputs_raw)
    # Gold is optional; validate only if non-empty.
    if gold_raw:
        validate_gold_set(prompts, gold_raw)

    # Labels are optional; validate if present.
    labels = validate_human_labels(prompts, outputs_by_id, labels_raw) if labels_raw else []

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    # Dataset overview
    domain_counts = Counter(p.domain for p in prompts)
    n_prompts = len(prompts)
    n_outputs = sum(len(outputs_by_id[p.id].outputs) for p in prompts if p.id in outputs_by_id)

    # Score aggregation
    all_scores_overall: dict[str, list[int]] = {c: [] for c in CRITERIA}
    scores_by_model: dict[str, dict[str, list[int]]] = defaultdict(lambda: {c: [] for c in CRITERIA})
    instr_hist: Counter[int] = Counter()
    corr_hist: Counter[int] = Counter()

    tag_counts: Counter[str] = Counter()

    # Failure mode pool
    failure_pool: list[dict[str, Any]] = []

    for lab in labels:
        # tags
        for m, tags in lab.error_tags.items():
            for t in tags:
                tag_counts[t] += 1

        # scores
        for m, crit_map in lab.scores.items():
            for c, v in crit_map.items():
                all_scores_overall[c].append(v)
                scores_by_model[m][c].append(v)
                if c == "instruction":
                    instr_hist[v] += 1
                if c == "correctness":
                    corr_hist[v] += 1

            # Collect candidates for failure examples.
            avg = statistics.mean(list(crit_map.values()))
            failure_pool.append(
                {
                    "id": lab.id,
                    "model": m,
                    "avg": avg,
                    "instruction": crit_map["instruction"],
                    "correctness": crit_map["correctness"],
                    "tags": lab.error_tags.get(m, []),
                    "notes": lab.notes,
                }
            )

    # Compute summary tables
    overall_rows = []
    for c in CRITERIA:
        vals = [float(v) for v in all_scores_overall[c]]
        overall_rows.append([c, _fmt_num(_safe_mean(vals)), _fmt_num(_safe_median(vals)), str(len(vals))])

    per_model_rows: list[list[str]] = []
    for model in sorted(scores_by_model.keys()):
        for c in CRITERIA:
            vals = [float(v) for v in scores_by_model[model][c]]
            per_model_rows.append([model, c, _fmt_num(_safe_mean(vals)), _fmt_num(_safe_median(vals)), str(len(vals))])

    # Constraint compliance quick check (optional, informative)
    constraint_violations: Counter[str] = Counter()
    if labels:
        # Evaluate only the worst-ranked output per label as a quick signal.
        for lab in labels:
            worst = lab.rank[-1]
            pr = next(p for p in prompts if p.id == lab.id)
            out_text = next(o.text for o in outputs_by_id[lab.id].outputs if o.model == worst)
            for v in check_constraints(pr, out_text):
                constraint_violations[v] += 1

    # Failure examples
    failure_pool_sorted = sorted(
        failure_pool,
        key=lambda x: (x["correctness"], x["instruction"], x["avg"]),
    )
    failure_examples = failure_pool_sorted[: min(10, len(failure_pool_sorted))]

    # Compose results.md
    results_lines: list[str] = []
    results_lines.append("# VietEvalKit — Results\n")
    results_lines.append("## Dataset overview\n")
    results_lines.append(f"- Prompts: **{n_prompts}**")
    results_lines.append(f"- Model-output bundles: **{len(outputs_by_id)}**")
    results_lines.append(f"- Total candidate outputs: **{n_outputs}**")
    results_lines.append(f"- Human-labeled prompts: **{len(labels)}**\n")

    results_lines.append("### Domain distribution\n")
    dom_rows = [[d, str(domain_counts[d])] for d in sorted(domain_counts.keys())]
    results_lines.append(_md_table(["domain", "count"], dom_rows) + "\n")

    results_lines.append("## Score summary\n")
    if not labels:
        results_lines.append("No labels yet. Run `python tools/label_cli.py` to create labels.\n")
    else:
        results_lines.append("### Overall (all models pooled)\n")
        results_lines.append(_md_table(["criterion", "mean", "median", "n"], overall_rows) + "\n")

        results_lines.append("### Per model\n")
        results_lines.append(_md_table(["model", "criterion", "mean", "median", "n"], per_model_rows) + "\n")

        results_lines.append("## Distribution\n")
        results_lines.append("### Instruction following (histogram)\n")
        results_lines.append(_histogram(dict(instr_hist)) + "\n")
        results_lines.append("### Correctness (histogram)\n")
        results_lines.append(_histogram(dict(corr_hist)) + "\n")

        results_lines.append("## Top error tags\n")
        if tag_counts:
            top_rows = [[t, str(c)] for t, c in tag_counts.most_common(20)]
            results_lines.append(_md_table(["tag", "count"], top_rows) + "\n")
        else:
            results_lines.append("(No error tags yet.)\n")

        results_lines.append("## Failure mode examples\n")
        if not failure_examples:
            results_lines.append("(No labels yet.)\n")
        else:
            for ex in failure_examples:
                pid = ex["id"]
                pr = next(p for p in prompts if p.id == pid)
                out_text = next(o.text for o in outputs_by_id[pid].outputs if o.model == ex["model"])
                results_lines.append(f"### {pid} — {ex['model']}\n")
                results_lines.append(f"**Prompt:** {pr.prompt}\n")
                results_lines.append("**Constraints:**\n" + format_constraints(pr.constraints) + "\n")
                results_lines.append("**Output snippet:**\n")
                results_lines.append("```\n" + _snippet(out_text) + "\n```\n")
                if ex["tags"]:
                    results_lines.append("**Tags:** " + ", ".join(ex["tags"]) + "\n")
                if ex["notes"]:
                    results_lines.append("**Notes:** " + ex["notes"] + "\n")

        if constraint_violations:
            results_lines.append("## Constraint check (quick signal)\n")
            rows = [[k, str(v)] for k, v in constraint_violations.most_common()]
            results_lines.append(_md_table(["violation", "count"], rows) + "\n")

    write_text_atomic(outdir / "results.md", "\n".join(results_lines).rstrip() + "\n")

    # Compose samples_before_after.md
    samples_lines: list[str] = []
    samples_lines.append("# VietEvalKit — Samples (Before / After)\n")
    samples_lines.append("> Curated examples with `rewrite_best` (human rewrite).\n")

    if not labels:
        samples_lines.append("No labels yet.\n")
    else:
        # Pick up to 20 labels with rewrite_best
        eligible = [lab for lab in labels if lab.rewrite_best.strip()]
        eligible = eligible[:20]
        for idx, lab in enumerate(eligible, start=1):
            pr = next(p for p in prompts if p.id == lab.id)
            worst_model = lab.rank[-1]
            worst_text = next(o.text for o in outputs_by_id[lab.id].outputs if o.model == worst_model)
            samples_lines.append(f"## Sample {idx}: {lab.id}\n")
            samples_lines.append(f"**Prompt:** {pr.prompt}\n")
            samples_lines.append("**Constraints:**\n" + format_constraints(pr.constraints) + "\n")
            samples_lines.append(f"**Worst output ({worst_model}) snippet:**\n")
            samples_lines.append("```\n" + _snippet(worst_text) + "\n```\n")
            samples_lines.append("**rewrite_best (full):**\n")
            samples_lines.append("```\n" + lab.rewrite_best.strip() + "\n```\n")
            if lab.notes.strip():
                samples_lines.append("**Notes:** " + lab.notes.strip() + "\n")

    write_text_atomic(outdir / "samples_before_after.md", "\n".join(samples_lines).rstrip() + "\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
