#!/usr/bin/env python3
"""Interactive labeling CLI for VietEvalKit.

Supports both:
- Interactive sessions (human-in-the-loop)
- Non-interactive mode (for tests / automation), reading answers from stdin

Data flow:
  prompts_v1.jsonl + model_outputs_v1.jsonl -> append to human_labels_v1.jsonl

Schema validation is done via tools.utils (manual validation, dataclasses).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import random
from pathlib import Path
import sys
import textwrap
from typing import Any

# Allow `python tools/label_cli.py` to work (ensure repo root on sys.path).
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.utils import (
    CRITERIA,
    ERROR_TAXONOMY_TAGS,
    read_jsonl,
    utc_now_compact,
    validate_human_labels,
    validate_model_outputs,
    validate_prompts,
    write_jsonl_atomic,
)


def _wrap_block(text: str, *, width: int = 92, indent: str = "") -> str:
    # Keep paragraphs; wrap each line.
    lines = text.splitlines() or [""]
    out: list[str] = []
    for ln in lines:
        if not ln.strip():
            out.append("")
            continue
        out.append(textwrap.fill(ln, width=width, subsequent_indent=indent, initial_indent=indent))
    return "\n".join(out)


def _print_section(title: str) -> None:
    print("\n" + "=" * 88)
    print(title)
    print("=" * 88)


class _Cmd(Exception):
    def __init__(self, cmd: str):
        self.cmd = cmd
        super().__init__(cmd)


def _read_line(prompt: str) -> str:
    try:
        s = input(prompt)
    except EOFError:
        # Non-interactive stdin ran out.
        raise SystemExit(2)
    s = s.rstrip("\n")
    if s.strip() in {"/skip", "/quit"}:
        raise _Cmd(s.strip())
    return s


def _parse_rank(raw: str, models: list[str]) -> list[str] | None:
    s = raw.strip()
    if not s:
        return None
    # Accept separators: comma, >, whitespace.
    s = s.replace(">", ",")
    parts = [p.strip() for p in s.split(",") if p.strip()]
    if not parts:
        return None

    # Support shorthand A/B/C when models are modelA/modelB/modelC.
    if set(models) == {"modelA", "modelB", "modelC"}:
        mapping = {"A": "modelA", "B": "modelB", "C": "modelC"}
        mapped: list[str] = []
        for p in parts:
            if p in mapping:
                mapped.append(mapping[p])
            else:
                mapped.append(p)
        parts = mapped

    if len(parts) != len(models):
        return None
    if set(parts) != set(models):
        return None
    if len(set(parts)) != len(parts):
        return None
    return parts


def _parse_scores_line(raw: str) -> list[int] | None:
    s = raw.strip().replace(",", " ")
    if not s:
        return None
    parts = [p for p in s.split() if p]
    if len(parts) != len(CRITERIA):
        return None
    try:
        vals = [int(p) for p in parts]
    except ValueError:
        return None
    if not all(1 <= v <= 5 for v in vals):
        return None
    return vals


def _prompt_rank(models: list[str]) -> list[str]:
    while True:
        try:
            raw = _read_line(
                f"Rank ({'/'.join(models)}). Example: B,A,C or modelB>modelA>modelC: "
            )
        except _Cmd as e:
            raise
        parsed = _parse_rank(raw, models)
        if parsed is not None:
            return parsed
        print(f"Invalid rank. Must include each model exactly once: {models}")


def _prompt_scores_for_model(model: str) -> dict[str, int]:
    while True:
        try:
            raw = _read_line(
                f"Scores for {model} (6 ints 1..5 in order {CRITERIA}): "
            )
        except _Cmd:
            raise
        vals = _parse_scores_line(raw)
        if vals is not None:
            return {crit: v for crit, v in zip(CRITERIA, vals)}

        # Fallback to per-criterion prompting.
        print("Invalid quick entry. Enter one criterion at a time.")
        out: dict[str, int] = {}
        try:
            for crit in CRITERIA:
                while True:
                    raw2 = _read_line(f"  {crit} (1..5): ")
                    try:
                        v = int(raw2.strip())
                    except ValueError:
                        print("  Must be an integer 1..5.")
                        continue
                    if 1 <= v <= 5:
                        out[crit] = v
                        break
                    print("  Must be 1..5.")
        except _Cmd:
            raise
        return out


def _prompt_tags_for_model(model: str) -> list[str]:
    allowed = sorted(ERROR_TAXONOMY_TAGS)
    hint = "(comma-separated; empty for none)"
    while True:
        try:
            raw = _read_line(f"Error tags for {model} {hint}: ")
        except _Cmd:
            raise
        s = raw.strip()
        if not s:
            return []
        tags = [t.strip() for t in s.split(",") if t.strip()]
        if len(tags) > 5:
            print("Max 5 tags per output.")
            continue
        bad = [t for t in tags if t not in ERROR_TAXONOMY_TAGS]
        if bad:
            print("Unknown tags:", bad)
            print("Allowed tags:", ", ".join(allowed))
            continue
        return tags


def _prompt_rewrite_best() -> str:
    print("Rewrite best (multi-line). Type /done on its own line to finish.")
    lines: list[str] = []
    while True:
        try:
            ln = _read_line("> ")
        except _Cmd:
            raise
        if ln.strip() == "/done":
            break
        lines.append(ln)
    return "\n".join(lines).strip()


def _prompt_notes() -> str:
    try:
        return _read_line("Notes (1 line; can be empty): ").strip()
    except _Cmd:
        raise


def _parse_ids(raw: str) -> list[str]:
    return [x.strip() for x in raw.split(",") if x.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VietEvalKit labeling CLI")
    ap.add_argument("--n", type=int, default=20, help="Prompts per session (default: 20)")
    ap.add_argument("--seed", type=int, default=42, help="Sampling seed (default: 42)")
    ap.add_argument("--prompts", default="data/prompts_v1.jsonl")
    ap.add_argument("--outputs", default="data/model_outputs_v1.jsonl")
    ap.add_argument("--labels", default="data/human_labels_v1.jsonl")
    ap.add_argument("--session-id", default=None)
    ap.add_argument(
        "--resume",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Avoid labeling ids that already exist in labels (default: true)",
    )
    ap.add_argument("--ids", default=None, help="Comma-separated explicit ids to label")
    ap.add_argument(
        "--non-interactive",
        action="store_true",
        help="Read answers from stdin (used by tests)",
    )

    args = ap.parse_args(argv)

    if args.n <= 0:
        print("--n must be > 0", file=sys.stderr)
        return 2

    prompts_raw = read_jsonl(args.prompts)
    outputs_raw = read_jsonl(args.outputs)
    labels_path = Path(args.labels)
    labels_raw = read_jsonl(labels_path)

    prompts = validate_prompts(prompts_raw)
    outputs_by_id = validate_model_outputs(prompts, outputs_raw)

    already_labeled: set[str] = {str(r.get("id")).strip() for r in labels_raw if isinstance(r.get("id"), str)}

    if args.session_id:
        session_id = args.session_id
    else:
        session_id = f"sess_{utc_now_compact()}"

    if args.ids:
        candidate_ids = _parse_ids(args.ids)
    else:
        candidate_ids = [p.id for p in prompts]
        if args.resume:
            candidate_ids = [pid for pid in candidate_ids if pid not in already_labeled]
        rng = random.Random(args.seed)
        rng.shuffle(candidate_ids)
        candidate_ids = candidate_ids[: args.n]

    if args.resume and args.ids:
        candidate_ids = [pid for pid in candidate_ids if pid not in already_labeled]

    if not candidate_ids:
        print("No prompts to label (maybe everything is already labeled).")
        return 0

    _print_section(f"Session: {session_id} | items: {len(candidate_ids)}")
    print("Commands: /skip to skip current prompt, /quit to end session.")

    saved = 0
    for i, pid in enumerate(candidate_ids, start=1):
        pr = next(p for p in prompts if p.id == pid)
        mo = outputs_by_id[pid]
        models = [oc.model for oc in mo.outputs]

        _print_section(f"Progress: {i}/{len(candidate_ids)} | id: {pid} | domain: {pr.domain} | difficulty: {pr.difficulty}")
        print("PROMPT:\n" + _wrap_block(pr.prompt, indent=""))
        print("\nCONSTRAINTS:")
        for k in sorted(pr.constraints.keys()):
            print(f"- {k}: {pr.constraints[k]}")

        print("\nOUTPUTS:")
        for oc in mo.outputs:
            print("\n" + "-" * 88)
            print(f"[{oc.model}]")
            print(_wrap_block(oc.text, indent=""))

        try:
            rank = _prompt_rank(models)
            scores: dict[str, dict[str, int]] = {}
            for m in models:
                scores[m] = _prompt_scores_for_model(m)
            error_tags: dict[str, list[str]] = {}
            for m in models:
                error_tags[m] = _prompt_tags_for_model(m)
            rewrite_best = _prompt_rewrite_best()
            notes = _prompt_notes()
        except _Cmd as e:
            if e.cmd == "/skip":
                print("Skipped.")
                continue
            if e.cmd == "/quit":
                print("Quitting session.")
                break
            raise
        except KeyboardInterrupt:
            print("\nInterrupted. Exiting cleanly (autosave happens after each item).")
            break

        record: dict[str, Any] = {
            "id": pid,
            "session_id": session_id,
            "rank": rank,
            "scores": scores,
            "error_tags": error_tags,
            "rewrite_best": rewrite_best,
            "notes": notes,
        }

        # Validate the new record before writing.
        validate_human_labels(prompts, outputs_by_id, [record])

        write_jsonl_atomic(labels_path, [record], append=True)
        saved += 1
        print(f"Saved label for {pid}. Total saved this run: {saved}")

    print(f"Done. Saved {saved} labels to {labels_path}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
